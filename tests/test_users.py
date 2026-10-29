"""Admin user management: create / deactivate / reset password, and what protects it."""
from django.test import Client

from accounts import mongo_auth as ma
from tests.base import MongoTestCase


def _login(username, password):
    c = Client()
    r = c.post('/login/', {'username': username, 'password': password})
    return c, r.status_code == 302


class UsersPageAccessTests(MongoTestCase):
    def test_admin_sees_list_and_navbar_link(self):
        r = self.login('admin_t').get('/users/')
        self.assertEqual(r.status_code, 200)
        for text in ['admin_t', 'op_t', 'Create an account', 'Reset password']:
            self.assertContains(r, text)
        self.assertContains(self.login('admin_t').get('/dashboard/'), 'href="/users/"')

    def test_operator_and_anonymous_are_blocked(self):
        self.assertEqual(self.login('op_t').get('/users/').status_code, 302)
        self.assertNotContains(self.login('op_t').get('/dashboard/'), 'href="/users/"')
        self.assertEqual(Client().get('/users/').status_code, 302)

    def test_password_hashes_are_never_listed_or_rendered(self):
        self.assertTrue(all('password_hash' not in u for u in ma.list_users()))
        self.assertNotContains(self.login('admin_t').get('/users/'), 'password_hash')

    def test_operator_cannot_use_any_user_action(self):
        c = self.login('op_t')
        uid = self.db.users.find_one({'username': 'admin_t'})['user_id']
        c.post('/users/create/', {'username': 'sneaky', 'password': 'password123', 'role': 'admin'})
        c.post(f'/users/{uid}/toggle/')
        c.post(f'/users/{uid}/password/', {'password': 'hijacked123'})
        self.assertIsNone(self.db.users.find_one({'username': 'sneaky'}))
        self.assertTrue(self.db.users.find_one({'user_id': uid})['is_active'])
        self.assertTrue(ma.verify_password('password123', self.db.users.find_one({'user_id': uid})['password_hash']))

    def test_actions_require_csrf_token(self):
        c = Client(enforce_csrf_checks=True)
        c.cookies['crimesketch_session'] = 'x'
        self.assertEqual(c.post('/users/create/', {'username': 'x'}).status_code, 403)


class CreateUserTests(MongoTestCase):
    def _create(self, **kw):
        data = {'username': 'client1', 'password': 'S3cure-pass', 'role': 'operator', 'email': ''}
        data.update(kw)
        return self.login('admin_t').post('/users/create/', data, follow=True)

    def test_admin_creates_operator_who_can_sign_in(self):
        r = self._create(email='c@example.com')
        self.assertContains(r, "Account &#x27;client1&#x27; (operator) created")
        doc = self.db.users.find_one({'username': 'client1'})
        self.assertEqual((doc['role'], doc['is_active'], doc['email']), ('operator', True, 'c@example.com'))
        self.assertNotIn('S3cure-pass', doc['password_hash'])            # stored only as a salted hash
        c, ok = _login('client1', 'S3cure-pass')
        self.assertTrue(ok)
        self.assertEqual(c.get('/dashboard/').status_code, 200)
        self.assertEqual(c.get('/users/').status_code, 302)             # and is still not an admin

    def test_admin_can_create_another_admin(self):
        self._create(username='boss2', role='admin')
        self.assertEqual(self.db.users.find_one({'username': 'boss2'})['role'], 'admin')
        c, ok = _login('boss2', 'S3cure-pass')
        self.assertEqual(c.get('/users/').status_code, 200)

    def test_validation_rejects_bad_input_and_creates_nothing(self):
        before = self.db.users.count_documents({})
        cases = [({'password': 'short'}, 'at least 8'), ({'username': 'a b'}, 'Username must be'),
                 ({'username': 'ab'}, 'Username must be'), ({'username': 'x' * 40}, 'Username must be'),
                 ({'role': 'superuser'}, 'Invalid role'), ({'email': 'not-an-email'}, 'valid email'),
                 ({'username': '<script>'}, 'Username must be')]
        for extra, msg in cases:
            r = self._create(**extra)
            self.assertContains(r, msg)
        self.assertEqual(self.db.users.count_documents({}), before)

    def test_duplicate_username_is_refused_case_insensitively(self):
        r = self._create(username='OP_T')
        self.assertContains(r, 'already exists')
        self.assertEqual(self.db.users.count_documents({'username': {'$regex': '^op_t$', '$options': 'i'}}), 1)

    def test_get_does_not_create(self):
        self.login('admin_t').get('/users/create/')
        self.assertEqual(self.db.users.count_documents({}), 2)


class DeactivateTests(MongoTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.login('admin_t')
        self.op_id = self.db.users.find_one({'username': 'op_t'})['user_id']

    def test_deactivated_user_cannot_sign_in_and_can_be_reactivated(self):
        self.admin.post(f'/users/{self.op_id}/toggle/')
        self.assertFalse(self.db.users.find_one({'user_id': self.op_id})['is_active'])
        self.assertFalse(_login('op_t', 'password123')[1])
        self.admin.post(f'/users/{self.op_id}/toggle/')
        self.assertTrue(_login('op_t', 'password123')[1])

    def test_existing_session_stops_working_immediately(self):
        op = self.login('op_t')
        self.assertEqual(op.get('/dashboard/').status_code, 200)
        self.admin.post(f'/users/{self.op_id}/toggle/')
        self.assertEqual(op.get('/dashboard/').status_code, 302)           # kicked out on the next request
        self.assertEqual(op.get('/search/live/').status_code, 302)
        self.assertEqual(op.post('/api/webcam/stream/').status_code, 302)

    def test_deleted_account_with_a_live_session_is_logged_out(self):
        op = self.login('op_t')
        self.db.users.delete_one({'user_id': self.op_id})
        self.assertEqual(op.get('/dashboard/').status_code, 302)

    def test_legacy_accounts_without_is_active_still_work(self):
        # accounts created before this feature have no is_active flag: they must keep working
        c = self.login('op_t')
        self.db.users.update_one({'user_id': self.op_id}, {'$unset': {'is_active': ''}})
        self.assertEqual(c.get('/dashboard/').status_code, 200)

    def test_admin_cannot_deactivate_self(self):
        me = self.db.users.find_one({'username': 'admin_t'})['user_id']
        r = self.admin.post(f'/users/{me}/toggle/', follow=True)
        self.assertContains(r, 'cannot deactivate your own')
        self.assertTrue(self.db.users.find_one({'user_id': me})['is_active'])

    def test_last_active_admin_is_protected_even_without_acting_user(self):
        me = self.db.users.find_one({'username': 'admin_t'})['user_id']
        with self.assertRaises(ValueError):
            ma.set_user_active(me, False)
        ma.create_user('admin2', 'password123', role='admin')
        ma.set_user_active(me, False)                                       # fine once another admin exists
        with self.assertRaises(ValueError):
            ma.set_user_active(self.db.users.find_one({'username': 'admin2'})['user_id'], False)

    def test_toggle_is_post_only_and_unknown_user_is_handled(self):
        self.admin.get(f'/users/{self.op_id}/toggle/')
        self.assertTrue(self.db.users.find_one({'user_id': self.op_id})['is_active'])
        r = self.admin.post('/users/NOPE/toggle/', follow=True)
        self.assertContains(r, 'User not found')


class PasswordResetTests(MongoTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.login('admin_t')
        self.op_id = self.db.users.find_one({'username': 'op_t'})['user_id']

    def test_reset_changes_the_password(self):
        r = self.admin.post(f'/users/{self.op_id}/password/', {'password': 'brand-new-pw'}, follow=True)
        self.assertContains(r, 'was changed')
        self.assertTrue(_login('op_t', 'brand-new-pw')[1])
        self.assertFalse(_login('op_t', 'password123')[1])

    def test_short_or_empty_password_is_rejected(self):
        for pw in ['', 'short']:
            r = self.admin.post(f'/users/{self.op_id}/password/', {'password': pw}, follow=True)
            self.assertContains(r, 'at least 8')
        self.assertTrue(_login('op_t', 'password123')[1])

    def test_unknown_user(self):
        self.assertContains(self.admin.post('/users/NOPE/password/', {'password': 'longenough1'}, follow=True), 'User not found')
