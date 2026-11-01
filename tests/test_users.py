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
        for text in ['admin_t', 'op_t', 'Create a client account', 'Reset password']:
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
        self.assertContains(r, "Client account &#x27;client1&#x27; created")
        doc = self.db.users.find_one({'username': 'client1'})
        self.assertEqual((doc['role'], doc['is_active'], doc['email']), ('operator', True, 'c@example.com'))
        self.assertNotIn('S3cure-pass', doc['password_hash'])            # stored only as a salted hash
        c, ok = _login('client1', 'S3cure-pass')
        self.assertTrue(ok)
        self.assertEqual(c.get('/dashboard/').status_code, 200)
        self.assertEqual(c.get('/users/').status_code, 302)             # and is still not an admin

    def test_the_form_only_offers_clients_and_forged_admin_requests_make_a_client(self):
        page = self.login('admin_t').get('/users/')
        self.assertNotContains(page, 'name="role"')
        self.assertContains(page, 'single admin')
        self._create(username='sneaky', role='admin')                      # forged POST
        self.assertEqual(self.db.users.find_one({'username': 'sneaky'})['role'], 'operator')
        self.assertEqual(self.db.users.count_documents({'role': 'admin'}), 1)

    def test_a_second_admin_can_never_be_created(self):
        with self.assertRaises(ValueError) as cm:
            ma.create_user('boss2', 'S3cure-pass', role='admin')
        self.assertIn('Only one admin', str(cm.exception))
        self.assertEqual(self.db.users.count_documents({'role': 'admin'}), 1)

    def test_first_admin_can_still_be_created_on_an_empty_database(self):
        self.db.users.delete_many({})
        self.assertEqual(ma.create_user('founder', 'S3cure-pass', role='admin')['role'], 'admin')

    def test_validation_rejects_bad_input_and_creates_nothing(self):
        before = self.db.users.count_documents({})
        cases = [({'password': 'short'}, 'at least 8'), ({'username': 'a b'}, 'Username must be'),
                 ({'username': 'ab'}, 'Username must be'), ({'username': 'x' * 40}, 'Username must be'),
                 ({'email': 'not-an-email'}, 'valid email'),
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
        self.db.users.insert_one({'user_id': 'USR_LEGACY', 'username': 'admin2', 'role': 'admin', 'is_active': True,
                                  'password_hash': ma.hash_password('password123')})   # an older extra admin
        ma.set_user_active(me, False)                                       # fine once another admin exists
        with self.assertRaises(ValueError):
            ma.set_user_active('USR_LEGACY', False)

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



class LegacyAccountTests(MongoTestCase):
    """Accounts created by older versions had no user_id: they broke the buttons (/users//toggle/)."""

    def setUp(self):
        super().setUp()
        self.db.users.insert_one({'username': 'old_admin', 'email': 'a@x.io', 'role': 'admin', 'is_active': True,
                                  'password_hash': ma.hash_password('password123')})      # no user_id, no created_at

    def test_listing_gives_the_account_an_id_and_saves_it(self):
        users = {u['username']: u for u in ma.list_users()}
        uid = users['old_admin']['user_id']
        self.assertTrue(uid)
        self.assertEqual(self.db.users.find_one({'username': 'old_admin'})['user_id'], uid)

    def test_users_page_has_no_empty_ids_in_any_link(self):
        r = self.login('admin_t').get('/users/')
        self.assertNotContains(r, '/users//')
        self.assertContains(r, 'old_admin')

    def test_legacy_account_can_be_deactivated_and_deleted(self):
        c = self.login('admin_t')
        uid = {u['username']: u for u in ma.list_users()}['old_admin']['user_id']
        c.post(f'/users/{uid}/toggle/')
        self.assertFalse(self.db.users.find_one({'user_id': uid})['is_active'])
        c.post(f'/users/{uid}/delete/')
        self.assertIsNone(self.db.users.find_one({'user_id': uid}))

    def test_legacy_account_can_sign_in_before_ever_being_listed(self):
        client, ok = _login('old_admin', 'password123')
        self.assertTrue(ok)
        self.assertTrue(self.db.users.find_one({'username': 'old_admin'}).get('user_id'))
        self.assertEqual(client.get('/dashboard/').status_code, 200)

    def test_extra_admin_warning_is_shown(self):
        self.assertContains(self.login('admin_t').get('/users/'), 'more than one admin')


import os
import shutil
import tempfile

from django.test import override_settings

MEDIA_DEL = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA_DEL)
class DeleteUserTests(MongoTestCase):
    def setUp(self):
        super().setUp()
        shutil.rmtree(MEDIA_DEL, ignore_errors=True)
        os.makedirs(MEDIA_DEL)
        self.admin = self.login('admin_t')
        self.op = self.db.users.find_one({'username': 'op_t'})
        self.files = {}
        for name in ('searches/orig_1.jpg', 'detected_faces/face_1.jpg', 'compare/q_FACE1.jpg', 'searches/other_orig.jpg'):
            path = os.path.join(MEDIA_DEL, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, 'wb').write(b'x')
            self.files[name] = path
        self.db.search_history.insert_many([
            {'search_id': 'S1', 'user': 'op_t', 'image_path': 'searches/orig_1.jpg'},
            {'search_id': 'S2', 'user': 'admin_t', 'image_path': 'searches/other_orig.jpg'}])
        self.db.detected_faces.insert_many([
            {'face_doc_id': 'FACE1', 'search_id': 'S1', 'face_image': 'detected_faces/face_1.jpg'},
            {'face_doc_id': 'FACE2', 'search_id': 'S2', 'face_image': 'detected_faces/none.jpg'}])
        self.db.search_results.insert_many([{'search_id': 'S1', 'rank': 1}, {'search_id': 'S2', 'rank': 1}])

    def test_confirmation_page_shows_counts_and_does_not_delete(self):
        r = self.admin.get(f"/users/{self.op['user_id']}/delete/")
        self.assertContains(r, 'op_t')
        self.assertContains(r, '<b>1</b> past search')
        self.assertIsNotNone(self.db.users.find_one({'user_id': self.op['user_id']}))

    def test_delete_keeps_searches_but_relabels_them(self):
        r = self.admin.post(f"/users/{self.op['user_id']}/delete/", follow=True)
        self.assertContains(r, 'was deleted')
        self.assertIsNone(self.db.users.find_one({'username': 'op_t'}))
        self.assertEqual(self.db.search_history.find_one({'search_id': 'S1'})['user'], 'op_t (deleted)')
        self.assertTrue(os.path.exists(self.files['searches/orig_1.jpg']))        # nothing purged

    def test_deleted_name_cannot_inherit_old_searches(self):
        self.admin.post(f"/users/{self.op['user_id']}/delete/")
        ma.create_user('op_t', 'password123', role='operator')                      # same name, brand-new account
        c, ok = _login('op_t', 'password123')
        self.assertTrue(ok)
        self.assertNotContains(c.get('/history/'), 'S1')
        self.assertEqual(c.get('/history/S1/').status_code, 302)

    def test_delete_with_purge_removes_records_and_files_of_that_user_only(self):
        self.admin.post(f"/users/{self.op['user_id']}/delete/", {'delete_searches': 'on'}, follow=True)
        self.assertIsNone(self.db.search_history.find_one({'search_id': 'S1'}))
        self.assertEqual(self.db.detected_faces.count_documents({'search_id': 'S1'}), 0)
        self.assertEqual(self.db.search_results.count_documents({'search_id': 'S1'}), 0)
        for gone in ('searches/orig_1.jpg', 'detected_faces/face_1.jpg', 'compare/q_FACE1.jpg'):
            self.assertFalse(os.path.exists(self.files[gone]), gone)
        self.assertIsNotNone(self.db.search_history.find_one({'search_id': 'S2'}))   # others untouched
        self.assertTrue(os.path.exists(self.files['searches/other_orig.jpg']))
        self.assertEqual(self.db.detected_faces.count_documents({'search_id': 'S2'}), 1)

    def test_purge_never_deletes_files_outside_the_media_folder(self):
        outside = os.path.join(os.path.dirname(MEDIA_DEL), 'precious.txt')
        open(outside, 'w').write('keep me')
        self.db.search_history.update_one({'search_id': 'S1'}, {'$set': {'image_path': '../precious.txt'}})
        self.admin.post(f"/users/{self.op['user_id']}/delete/", {'delete_searches': 'on'})
        self.assertTrue(os.path.exists(outside))
        os.remove(outside)

    def test_deleted_users_session_and_login_stop_working(self):
        op = self.login('op_t')
        self.admin.post(f"/users/{self.op['user_id']}/delete/")
        self.assertEqual(op.get('/dashboard/').status_code, 302)
        self.assertFalse(_login('op_t', 'password123')[1])

    def test_admin_cannot_delete_self_or_the_last_admin(self):
        me = self.db.users.find_one({'username': 'admin_t'})['user_id']
        self.assertContains(self.admin.post(f'/users/{me}/delete/', follow=True), 'cannot delete your own')
        self.assertIsNotNone(self.db.users.find_one({'user_id': me}))
        with self.assertRaises(ValueError):
            ma.delete_user(me, acting_user_id='someone-else')                      # last admin, even if "someone else" asks

    def test_extra_legacy_admin_can_be_deleted_by_the_admin(self):
        self.db.users.insert_one({'user_id': 'USR_X', 'username': 'victor', 'role': 'admin', 'is_active': False})
        self.admin.post('/users/USR_X/delete/')
        self.assertIsNone(self.db.users.find_one({'user_id': 'USR_X'}))
        self.assertEqual(self.db.users.count_documents({'role': 'admin'}), 1)

    def test_operator_and_anonymous_cannot_delete(self):
        uid = self.db.users.find_one({'username': 'admin_t'})['user_id']
        self.login('op_t').post(f'/users/{uid}/delete/')
        Client().post(f'/users/{uid}/delete/')
        self.assertIsNotNone(self.db.users.find_one({'user_id': uid}))

    def test_get_never_deletes_and_unknown_user_is_handled(self):
        self.admin.get(f"/users/{self.op['user_id']}/delete/")
        self.assertIsNotNone(self.db.users.find_one({'username': 'op_t'}))
        self.assertContains(self.admin.get('/users/NOPE/delete/', follow=True), 'User not found')


def tearDownModule():
    shutil.rmtree(MEDIA_DEL, ignore_errors=True)
