from django.test import Client
from accounts.mongo_auth import hash_password, verify_password
from tests.base import MongoTestCase


class AuthTests(MongoTestCase):
    def test_password_is_hashed_not_plain(self):
        u = self.db.users.find_one({'username': 'admin_t'})
        self.assertNotIn('password123', u['password_hash'])
        self.assertTrue(verify_password('password123', u['password_hash']))
        self.assertFalse(verify_password('wrong', u['password_hash']))

    def test_hash_is_salted(self):
        self.assertNotEqual(hash_password('same'), hash_password('same'))

    def test_login_success_and_logout(self):
        c = self.login('admin_t')
        self.assertEqual(c.get('/dashboard/').status_code, 200)
        c.get('/logout/')
        self.assertEqual(c.get('/dashboard/').status_code, 302)

    def test_login_failure(self):
        r = Client().post('/login/', {'username': 'admin_t', 'password': 'nope'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Invalid username or password')

    def test_login_requires_csrf(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.post('/login/', {'username': 'a', 'password': 'b'}).status_code, 403)

    def test_anonymous_redirected(self):
        for url in ['/dashboard/', '/candidates/', '/history/', '/search/sketch/', '/search/live/', '/profile/']:
            self.assertEqual(Client().get(url).status_code, 302, url)


class PermissionTests(MongoTestCase):
    def test_operator_cannot_open_evaluation(self):
        r = self.login('op_t').get('/evaluation/')
        self.assertEqual(r.status_code, 302)

    def test_admin_can_open_evaluation(self):
        self.assertEqual(self.login('admin_t').get('/evaluation/').status_code, 200)

    def test_operator_cannot_change_settings(self):
        self.login('op_t').post('/settings/', {'top_k': '10'})
        self.assertIsNone(self.db.system_settings.find_one({'key': 'main'}))

    def test_admin_can_change_settings(self):
        self.login('admin_t').post('/settings/', {'top_k': '10', 'max_webcam_faces': '4',
                                                  'similarity_metric': 'euclidean', 'system_name': 'X'})
        s = self.db.system_settings.find_one({'key': 'main'})
        self.assertEqual((s['top_k'], s['max_webcam_faces'], s['similarity_metric']), (10, 4, 'euclidean'))

    def test_operator_cannot_delete_candidate(self):
        self.db.candidates.insert_one({'candidate_id': 'C1', 'name': 'n', 'status': 'active'})
        self.login('op_t').post('/candidates/C1/delete/')
        self.assertIsNotNone(self.db.candidates.find_one({'candidate_id': 'C1'}))

    def test_operator_cannot_view_others_history(self):
        self.db.search_history.insert_one({'search_id': 'S1', 'user': 'admin_t', 'search_type': 'IMAGE'})
        r = self.login('op_t').get('/history/S1/')
        self.assertEqual(r.status_code, 302)
