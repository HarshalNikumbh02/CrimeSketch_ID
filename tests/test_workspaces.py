"""Per-client workspaces: clients must never see, search, open or change each other's data."""
import os
import shutil
import tempfile
from datetime import datetime
from unittest import mock

import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings, Client

from accounts import mongo_auth as ma
from search import search_service
from tests.base import MongoTestCase
from tests.test_candidates_search import _fake_face_result, _png
from tests.test_live import _jpeg

MEDIA_WS = tempfile.mkdtemp()
SAME = [1.0, 0.0, 0.0]          # identical embedding in every workspace: only scoping can keep them apart


class WorkspaceBase(MongoTestCase):
    def setUp(self):
        super().setUp()
        search_service._last_persist.clear()
        self.a = ma.create_user('client_a', 'password123', role='operator')['user_id']
        self.b = ma.create_user('client_b', 'password123', role='operator')['user_id']
        for owner, cid, name in ((self.a, 'CA', 'Alice Ref'), (self.b, 'CB', 'Bob Ref'), (self.admin_id, 'CADM', 'Admin Ref'),
                                 (None, 'CLEGACY', 'Legacy Ref')):
            doc = {'candidate_id': cid, 'name': name, 'status': 'active', 'embedding': SAME, 'embedding_model': 'hog-fallback',
                   'created_at': datetime.utcnow()}
            if owner:
                doc['owner_id'] = owner
            self.db.candidates.insert_one(doc)
        for owner, sid in ((self.a, 'SA'), (self.b, 'SB')):
            self.db.search_history.insert_one({'owner_id': owner, 'search_id': sid, 'user': 'x', 'search_type': 'IMAGE',
                                               'created_at': datetime.utcnow(), 'processing_time': 0.5, 'face_count': 1,
                                               'status': 'completed'})
            self.db.detected_faces.insert_one({'owner_id': owner, 'face_doc_id': 'F' + sid, 'search_id': sid, 'face_index': 0,
                                               'match_status': 'match'})
            self.db.search_results.insert_one({'owner_id': owner, 'search_id': sid, 'detected_face_id': 'F' + sid,
                                               'candidate_id': 'CA' if owner == self.a else 'CB', 'rank': 1,
                                               'similarity_score': 90.0, 'distance': 0.1})

    def as_client(self, name):
        c = Client()
        assert c.post('/login/', {'username': name, 'password': 'password123'}).status_code == 302
        return c

    def search(self, client, kind='IMAGE'):
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model',
                        return_value=(np.array(SAME, np.float32), 'hog-fallback')):
            return client.post('/api/sketch/analyze/', {'image': _jpeg(), 'search_type': kind}).json()

    @staticmethod
    def ids(result):
        return [c['candidate_id'] for c in result['results'][0]['ranked_candidates']]


@override_settings(MEDIA_ROOT=MEDIA_WS)
class SearchIsolationTests(WorkspaceBase):
    def test_each_client_only_ranks_their_own_reference_people(self):
        self.assertEqual(self.ids(self.search(self.as_client('client_a'))), ['CA'])
        self.assertEqual(self.ids(self.search(self.as_client('client_b'))), ['CB'])

    def test_admin_searches_own_workspace_including_pre_workspace_data(self):
        self.assertEqual(sorted(self.ids(self.search(self.login('admin_t')))), ['CADM', 'CLEGACY'])

    def test_a_client_never_matches_pre_workspace_data(self):
        self.assertNotIn('CLEGACY', self.ids(self.search(self.as_client('client_a'))))

    def test_search_records_and_files_belong_to_the_searcher(self):
        d = self.search(self.as_client('client_a'), 'SKETCH')
        sid = d['search_id']
        rec = self.db.search_history.find_one({'search_id': sid})
        self.assertEqual(rec['owner_id'], self.a)
        self.assertTrue(rec['image_path'].startswith(f'searches/{self.a}/'))
        face = self.db.detected_faces.find_one({'search_id': sid})
        self.assertEqual(face['owner_id'], self.a)
        self.assertTrue(face['face_image'].startswith(f'detected_faces/{self.a}/'))
        self.assertEqual({r['owner_id'] for r in self.db.search_results.find({'search_id': sid})}, {self.a})

    def test_live_candidate_cache_is_per_workspace(self):
        for _ in range(2):                         # alternate inside the cache window
            for name, expect in (('client_a', 'CA'), ('client_b', 'CB')):
                with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
                     mock.patch('search.search_service.extract_embedding_with_model',
                                return_value=(np.array(SAME, np.float32), 'hog-fallback')):
                    d = self.as_client(name).post('/api/webcam/stream/', {'frame': _jpeg(), 'match': '1'}).json()
                self.assertEqual([c['candidate_id'] for c in d['faces'][0]['ranked_candidates']], [expect], name)

    def test_saved_live_search_belongs_to_the_client(self):
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model',
                        return_value=(np.array(SAME, np.float32), 'hog-fallback')):
            d = self.as_client('client_b').post('/api/webcam/stream/', {'frame': _jpeg(), 'persist': '1'}).json()
        self.assertTrue(d['persisted'])
        self.assertEqual(self.db.search_history.find_one({'search_id': d['search_id']})['owner_id'], self.b)


class DataIsolationTests(WorkspaceBase):
    def test_candidate_list_and_api_show_only_own(self):
        a = self.as_client('client_a')
        page = a.get('/candidates/')
        self.assertContains(page, 'Alice Ref')
        for other in ('Bob Ref', 'Admin Ref', 'Legacy Ref'):
            self.assertNotContains(page, other)
        self.assertEqual([c['candidate_id'] for c in a.get('/api/candidates/').json()['candidates']], ['CA'])

    def test_other_workspaces_candidates_cannot_be_opened_edited_deleted_or_regenerated(self):
        a = self.as_client('client_a')
        for url in ('/candidates/CB/', '/candidates/CB/edit/', '/candidates/CB/delete/'):
            self.assertEqual(a.get(url).status_code, 302, url)
        a.post('/candidates/CB/edit/', {'name': 'HACKED', 'status': 'active'})
        a.post('/candidates/CB/delete/')
        a.post('/candidates/CB/regenerate/')
        a.post('/candidates/CLEGACY/delete/')
        self.assertEqual(self.db.candidates.find_one({'candidate_id': 'CB'})['name'], 'Bob Ref')
        self.assertIsNotNone(self.db.candidates.find_one({'candidate_id': 'CLEGACY'}))

    def test_clients_manage_their_own_reference_people(self):
        a = self.as_client('client_a')
        a.post('/candidates/CA/edit/', {'name': 'Alice Renamed', 'status': 'active'})
        self.assertEqual(self.db.candidates.find_one({'candidate_id': 'CA'})['name'], 'Alice Renamed')
        self.assertEqual(a.get('/candidates/CA/delete/').status_code, 200)      # confirmation page
        a.post('/candidates/CA/delete/')
        self.assertIsNone(self.db.candidates.find_one({'candidate_id': 'CA'}))
        self.assertIsNotNone(self.db.candidates.find_one({'candidate_id': 'CB'}))

    def test_history_search_detail_compare_and_api_are_private(self):
        a = self.as_client('client_a')
        self.assertContains(a.get('/history/'), 'SA')
        self.assertNotContains(a.get('/history/'), 'SB')
        self.assertEqual(a.get('/history/SB/').status_code, 302)
        self.assertEqual(a.get('/search/compare/SB/FSB/CB/').status_code, 302)
        self.assertEqual(a.get('/api/search/SB/').status_code, 403)
        self.assertEqual(a.get('/api/search/SA/').json()['success'], True)

    def test_dashboard_and_analytics_count_only_own_data(self):
        self.db.search_history.insert_one({'owner_id': self.a, 'search_id': 'SA2', 'user': 'x', 'search_type': 'IMAGE',
                                           'created_at': datetime.utcnow(), 'processing_time': 0.2, 'status': 'completed'})
        a, b = self.as_client('client_a'), self.as_client('client_b')
        da, db_ = a.get('/dashboard/'), b.get('/dashboard/')
        self.assertEqual((da.context['total_searches'], da.context['total_candidates']), (2, 1))
        self.assertEqual((db_.context['total_searches'], db_.context['total_candidates']), (1, 1))
        self.assertEqual(a.get('/analytics/').context['total_searches'], 2)
        self.assertEqual(b.get('/analytics/').context['total_searches'], 1)
        self.assertEqual(da.context['outcomes']['total'], 1)
        self.assertEqual([m['name'] for m in da.context['top_matches']], ['Alice Ref'])

    def test_a_brand_new_client_starts_with_an_empty_application(self):
        ma.create_user('fresh_client', 'password123', role='operator')
        c = self.as_client('fresh_client')
        d = c.get('/dashboard/')
        self.assertEqual((d.context['total_candidates'], d.context['total_searches'], d.context['activity_total']), (0, 0, 0))
        self.assertContains(d, 'Your workspace is empty')
        page = c.get('/candidates/')
        for name in ('Alice Ref', 'Bob Ref', 'Admin Ref', 'Legacy Ref'):
            self.assertNotContains(page, name)
        self.assertContains(page, 'No candidates yet')
        self.assertNotContains(c.get('/history/'), 'SA')

    def test_admin_users_page_shows_each_workspace_size(self):
        page = self.login('admin_t').get('/users/')
        self.assertContains(page, '<b>1</b> reference')
        self.assertContains(page, 'Open workspace')


@override_settings(MEDIA_ROOT=MEDIA_WS)
class AdminWorkspaceSwitchTests(WorkspaceBase):
    def switch(self, c, target, nxt='/candidates/'):
        return c.post('/workspace/switch/', {'user_id': target, 'next': nxt})

    def test_default_is_own_workspace_with_pre_workspace_data(self):
        page = self.login('admin_t').get('/candidates/')
        self.assertContains(page, 'Admin Ref')
        self.assertContains(page, 'Legacy Ref')
        self.assertNotContains(page, 'Alice Ref')

    def test_switching_shows_exactly_that_clients_data_and_a_banner(self):
        c = self.login('admin_t')
        self.switch(c, self.a)
        page = c.get('/candidates/')
        self.assertContains(page, 'Alice Ref')
        for other in ('Bob Ref', 'Admin Ref', 'Legacy Ref'):
            self.assertNotContains(page, other)
        self.assertContains(page, 'workspace of <b>client_a</b>')
        self.assertEqual(c.get('/dashboard/').context['total_candidates'], 1)
        self.switch(c, '')                                                    # back to my workspace
        back = c.get('/candidates/')
        self.assertContains(back, 'Admin Ref')
        self.assertNotContains(back, 'workspace of <b>')

    def test_admin_searches_and_adds_inside_the_chosen_workspace(self):
        c = self.login('admin_t')
        self.switch(c, self.a)
        self.assertEqual(self.ids(self.search(c)), ['CA'])
        self.assertEqual(self.db.search_history.find_one({'search_id': self.search(c)['search_id']})['owner_id'], self.a)
        with mock.patch('core.preprocessing.image_preprocessor.detect_faces_detailed') as det:
            det.return_value = [{'bbox': (20, 20, 200, 200), 'confidence': 0.9, 'landmarks': None, 'detector': 'Haar'}]
            f = SimpleUploadedFile('p.png', _png(textured=True), content_type='image/png')
            c.post('/candidates/add/', {'name': 'Added by admin', 'reference_image': f})
        added = self.db.candidates.find_one({'name': 'Added by admin'})
        self.assertEqual(added['owner_id'], self.a)
        self.assertTrue(added['reference_image_path'].startswith(f'candidates/{self.a}/'))

    def test_admin_can_open_any_clients_search_and_media(self):
        c = self.login('admin_t')
        self.assertEqual(c.get('/history/SB/').status_code, 200)
        os.makedirs(os.path.join(MEDIA_WS, 'candidates', self.b), exist_ok=True)
        open(os.path.join(MEDIA_WS, 'candidates', self.b, 'x.jpg'), 'wb').write(b'x')
        self.assertEqual(c.get(f'/media/candidates/{self.b}/x.jpg').status_code, 200)

    def test_redirect_after_switching_is_local_only(self):
        c = self.login('admin_t')
        for evil in ('//evil.example', 'https://evil.example', '\\\\evil.example', 'javascript:alert(1)'):
            self.assertEqual(self.switch(c, self.a, evil)['Location'], '/dashboard/', evil)
        self.assertEqual(self.switch(c, self.a, '/history/')['Location'], '/history/')

    def test_unknown_target_is_ignored(self):
        c = self.login('admin_t')
        self.switch(c, 'NOPE')
        self.assertContains(c.get('/candidates/'), 'Admin Ref')
        self.assertNotContains(c.get('/candidates/'), 'workspace of <b>')

    def test_clients_cannot_switch_and_a_forged_session_value_is_ignored(self):
        a = self.as_client('client_a')
        self.switch(a, self.b)
        page = a.get('/candidates/')
        self.assertContains(page, 'Alice Ref')
        self.assertNotContains(page, 'Bob Ref')
        s = a.session
        s['workspace_id'] = self.b                                              # even a tampered session cannot move a client
        s.save()
        self.assertNotContains(a.get('/candidates/'), 'Bob Ref')

    def test_switcher_is_shown_to_the_admin_only(self):
        self.assertContains(self.login('admin_t').get('/dashboard/'), 'ws-switch')
        self.assertNotContains(self.as_client('client_a').get('/dashboard/'), 'ws-switch')


@override_settings(MEDIA_ROOT=MEDIA_WS)
class NewClientFlowTests(WorkspaceBase):
    def test_admin_creates_a_client_who_gets_a_private_empty_workspace_and_can_add_people(self):
        self.login('admin_t').post('/users/create/', {'username': 'newbie', 'password': 'S3cure-pass', 'email': ''})
        c = Client()
        self.assertEqual(c.post('/login/', {'username': 'newbie', 'password': 'S3cure-pass'}).status_code, 302)
        self.assertContains(c.get('/dashboard/'), 'Your workspace is empty')
        with mock.patch('core.preprocessing.image_preprocessor.detect_faces_detailed') as det:
            det.return_value = [{'bbox': (20, 20, 200, 200), 'confidence': 0.9, 'landmarks': None, 'detector': 'Haar'}]
            c.post('/candidates/add/', {'name': 'First person', 'reference_image': SimpleUploadedFile('p.png', _png(textured=True), content_type='image/png')})
        uid = self.db.users.find_one({'username': 'newbie'})['user_id']
        mine = self.db.candidates.find_one({'name': 'First person'})
        self.assertEqual(mine['owner_id'], uid)
        self.assertNotContains(self.as_client('client_a').get('/candidates/'), 'First person')
        self.assertEqual(c.get(f"/media/{mine['reference_image_path']}").status_code, 200)
        self.assertEqual(self.as_client('client_a').get(f"/media/{mine['reference_image_path']}").status_code, 403)


def tearDownModule():
    shutil.rmtree(MEDIA_WS, ignore_errors=True)
