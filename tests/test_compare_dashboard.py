"""Side-by-side comparison page, original-image storage and the data-driven dashboard."""
import os
import shutil
import tempfile
from datetime import datetime, timedelta
from unittest import mock

import cv2
import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from tests.base import MongoTestCase
from tests.test_candidates_search import _fake_face_result

MEDIA = tempfile.mkdtemp()


def _write(rel, w=300, h=300, shade=120):
    path = os.path.join(MEDIA, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = np.full((h, w, 3), shade, np.uint8)
    img[::10] = 30
    cv2.imwrite(path, img)
    return rel


@override_settings(MEDIA_ROOT=MEDIA)
class CompareTests(MongoTestCase):
    def setUp(self):
        super().setUp()
        shutil.rmtree(os.path.join(MEDIA, 'compare'), ignore_errors=True)       # no cached crops between tests
        self.db.search_history.insert_one({
            'owner_id': self.op_id, 'search_id': 'S1', 'user': 'op_t', 'search_type': 'SKETCH', 'uploaded_image': 'sketch.jpg',
            'image_path': _write('searches/orig_S1.jpg', 400, 500), 'created_at': datetime.utcnow(), 'face_count': 1})
        self.db.detected_faces.insert_one({
            'owner_id': self.op_id, 'face_doc_id': 'F1', 'search_id': 'S1', 'face_index': 0, 'bounding_box': [100, 120, 160, 160],
            'face_image': 'detected_faces\\f1.jpg', 'confidence': 0.91, 'match_threshold': 0.363})
        for i, (cid, name, score, ok) in enumerate([('C1', 'Demo Person 01', 82.4, True), ('C2', 'Demo Person 02', 21.0, False)], 1):
            self.db.candidates.insert_one({
                'owner_id': self.op_id, 'candidate_id': cid, 'name': name, 'age': '30', 'gender': 'Male', 'status': 'active',
                'reference_image_path': _write(f'candidates/{cid}.jpg'), 'face_image_path': f'candidates/{cid}_face.jpg',
                'updated_at': datetime.utcnow()})
            self.db.search_results.insert_one({
                'owner_id': self.op_id, 'search_id': 'S1', 'detected_face_id': 'F1', 'candidate_id': cid, 'similarity_score': score,
                'distance': round(1 - score / 100, 4), 'rank': i, 'is_match': ok})
        self.url = '/search/compare/S1/F1/'

    def _get(self, cid='C1', user='op_t'):
        with mock.patch('core.utils.compare.preprocess_image_for_search') as det:
            det.return_value = {'success': True, 'original': np.full((300, 300, 3), 120, np.uint8),
                                'faces': [{'bbox': (80, 70, 140, 140)}]}
            return self.login(user).get(f'{self.url}{cid}/')

    def test_page_shows_both_images_side_by_side_with_score(self):
        r = self._get()
        self.assertEqual(r.status_code, 200)
        for text in ['Demo Person 01', 'Query', 'Reference', 'Side by side', 'Overlay', '82.4', '#1 of 2', 'Potential match']:
            self.assertContains(r, text)
        self.assertContains(r, f'compare/{self.op_id}/q_F1.jpg')          # generated query face crop (owner folder)
        self.assertContains(r, f'compare/{self.op_id}/c_C1_')              # generated candidate face crop
        self.assertContains(r, 'searches/orig_S1.jpg')        # full image available for the toggle

    def test_crops_are_created_on_disk(self):
        self._get()
        q = cv2.imread(os.path.join(MEDIA, 'compare', self.op_id, 'q_F1.jpg'))
        self.assertIsNotNone(q)
        self.assertGreater(q.shape[0], 160)                   # padded region, not the 128 px thumbnail

    def test_lead_and_behind_are_shown(self):
        self.assertContains(self._get('C1'), 'Lead over #2')
        self.assertContains(self._get('C1'), '+61.4 pts')              # 82.4 - 21.0
        self.assertContains(self._get('C2'), 'Behind #1')
        self.assertContains(self._get('C2'), '\u221261.4 pts')

    def test_below_threshold_candidate_is_labelled(self):
        r = self._get('C2')
        self.assertContains(r, 'Below threshold')
        self.assertContains(r, '#2 of 2')

    def test_navigation_between_ranked_candidates(self):
        r = self._get('C1')
        self.assertContains(r, 'id="nextLink"')
        self.assertNotContains(r, 'id="prevLink"')
        self.assertContains(self._get('C2'), 'id="prevLink"')
        self.assertContains(r, f'{self.url}C2/')

    def test_windows_backslash_paths_are_normalised(self):
        self.db.search_history.update_one({'search_id': 'S1'}, {'$unset': {'image_path': ''}})
        r = self._get()                                       # old record: falls back to the stored thumbnail
        self.assertNotContains(r, '\\')
        self.assertContains(r, 'detected_faces/f1.jpg')

    def test_access_control(self):
        from accounts.mongo_auth import create_user
        self.assertEqual(self.client.get(f'{self.url}C1/').status_code, 302)                      # anonymous
        create_user('other_client', 'password123', role='operator')
        self.assertEqual(self._get(user='other_client').status_code, 302)                          # a different client
        self.assertEqual(self._get(user='op_t').status_code, 200)                                  # the owner
        self.assertEqual(self._get(user='admin_t').status_code, 200)                               # the admin can open any

    def test_a_search_and_candidate_from_different_workspaces_are_never_mixed(self):
        self.db.candidates.update_one({'candidate_id': 'C1'}, {'$set': {'owner_id': self.admin_id}})
        self.assertEqual(self._get('C1', user='admin_t').status_code, 302)                          # even for the admin

    def test_unknown_ids_redirect_gracefully(self):
        c = self.login('op_t')
        self.assertEqual(c.get('/search/compare/NOPE/F1/C1/').status_code, 302)
        self.assertEqual(c.get(f'{self.url}C9/').status_code, 302)
        self.db.candidates.delete_one({'candidate_id': 'C1'})
        self.assertEqual(c.get(f'{self.url}C1/').status_code, 302)                                 # removed candidate

    def test_results_and_history_link_to_compare(self):
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model', return_value=(np.array([1, 0, 0], np.float32), 'hog-fallback')):
            self.db.candidates.insert_one({'owner_id': self.op_id, 'candidate_id': 'C3', 'name': 'Demo Person 03', 'status': 'active',
                                           'embedding': [1.0, 0.0, 0.0], 'embedding_model': 'hog-fallback'})
            f = SimpleUploadedFile('q.jpg', cv2.imencode('.jpg', np.full((200, 200, 3), 99, np.uint8))[1].tobytes())
            r = self.login('op_t').post('/search/sketch/', {'sketch_image': f})
        self.assertContains(r, '/search/compare/SRCH')
        self.assertContains(r, 'Compare')
        sid = self.db.search_history.find_one({'search_id': {'$regex': '^SRCH'}})['search_id']
        h = self.login('op_t').get(f'/history/{sid}/')
        self.assertContains(h, f'/search/compare/{sid}/')

    def test_run_search_stores_original_image(self):
        from search.search_service import run_search
        self.db.candidates.insert_one({'candidate_id': 'C3', 'name': 'x', 'status': 'active', 'embedding': [1.0, 0, 0], 'embedding_model': 'hog-fallback'})
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model', return_value=(np.array([1, 0, 0], np.float32), 'hog-fallback')):
            res = run_search(np.zeros((50, 50, 3), np.uint8), 'IMAGE', {'username': 'op_t'}, 'a.png')
        rec = self.db.search_history.find_one({'search_id': res['search_id']})
        self.assertTrue(rec['image_path'].startswith('searches/'))
        self.assertNotIn('\\', rec['image_path'])
        self.assertTrue(os.path.exists(os.path.join(MEDIA, rec['image_path'])))


class DashboardDataTests(MongoTestCase):
    def test_activity_series_is_zero_filled_and_real(self):
        from dashboard.views import activity_series
        now = datetime.utcnow()
        for i, d in enumerate((0, 0, 1, 3)):
            self.db.search_history.insert_one({'search_id': f'S{i}', 'created_at': now - timedelta(days=d)})
        series, total = activity_series(self.db.search_history, days=14)
        self.assertEqual(len(series), 14)
        self.assertEqual(total, 4)
        self.assertEqual(series[-1]['count'], 2)                 # today
        self.assertEqual(series[-2]['count'], 1)
        self.assertEqual(series[-3]['count'], 0)
        self.assertEqual(series[-1]['pct'], 100)

    def test_outcome_summary_merges_none_and_unmatched(self):
        from dashboard.views import outcome_summary
        for i, st in enumerate(['match', 'match', 'unknown', 'unmatched', None]):
            self.db.detected_faces.insert_one({'face_doc_id': f'F{i}', 'match_status': st})
        o = outcome_summary(self.db.detected_faces)
        self.assertEqual((o['total'], o['match'], o['unknown'], o['other']), (5, 2, 1, 2))
        self.assertEqual(o['match_pct'], 40.0)

    def test_outcome_summary_empty(self):
        from dashboard.views import outcome_summary
        self.assertEqual(outcome_summary(self.db.detected_faces)['total'], 0)

    def test_dashboard_renders_empty_and_with_data(self):
        c = self.login('admin_t')
        r = c.get('/dashboard/')
        self.assertContains(r, 'Not enough data')
        self.assertContains(r, 'System status')
        now = datetime.utcnow()
        self.db.search_history.insert_one({'search_id': 'S1', 'search_type': 'IMAGE', 'user': 'admin_t', 'created_at': now,
                                           'processing_time': 0.4, 'face_count': 1, 'status': 'completed'})
        self.db.detected_faces.insert_one({'face_doc_id': 'F1', 'search_id': 'S1', 'face_index': 0, 'face_image': 'detected_faces\\x.jpg', 'match_status': 'unknown'})
        self.db.candidates.insert_one({'candidate_id': 'C1', 'name': 'n', 'status': 'active', 'embedding': [1.0]})
        r = c.get('/dashboard/')
        self.assertEqual(r.context['activity_total'], 1)
        self.assertEqual(r.context['outcomes']['unknown'], 1)
        self.assertEqual(r.context['refs_ready'], 1)
        self.assertContains(r, 'Unknown face')
        self.assertContains(r, 'detected_faces/x.jpg')          # backslash path normalised
        self.assertContains(r, 'Reference embeddings')

    def test_dashboard_never_invents_numbers_for_empty_db(self):
        r = self.login('admin_t').get('/dashboard/')
        self.assertEqual(r.context['activity_total'], 0)
        self.assertEqual(r.context['outcomes']['total'], 0)
        self.assertIsNone(r.context['avg_processing_time'])


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)
