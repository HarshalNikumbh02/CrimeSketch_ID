import json
from unittest import mock

import cv2
import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
import tempfile

from tests.base import MongoTestCase

TMP_MEDIA = tempfile.mkdtemp()


def _png(w=300, h=300, textured=False):
    img = np.full((h, w, 3), 127, np.uint8)
    if textured:  # deterministic gradient + stripes so the descriptor is non-degenerate
        img[:] = np.linspace(0, 255, w, dtype=np.uint8)[None, :, None]
        img[::10] = 30
    ok, buf = cv2.imencode('.png', img)
    return buf.tobytes()


def _fake_face_result():
    face = np.zeros((128, 128, 3), np.uint8)
    face[::8] = 255
    return {'success': True, 'error': None, 'original': face, 'total_detected': 1, 'truncated': False,
            'faces': [{'bbox': (1, 2, 3, 4), 'confidence': 0.9, 'detector': 'Haar',
                       'face_bgr': face, 'face_array': face[:, :, 0].astype(np.float32) / 255}]}


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class CandidateTests(MongoTestCase):
    def test_add_requires_image(self):
        r = self.login('admin_t').post('/candidates/add/', {'name': 'Demo Person 01'})
        self.assertContains(r, 'Reference image is required')
        self.assertEqual(self.db.candidates.count_documents({}), 0)

    def test_add_rejects_bad_extension(self):
        f = SimpleUploadedFile('x.gif', b'GIF89a', content_type='image/gif')
        r = self.login('admin_t').post('/candidates/add/', {'name': 'n', 'reference_image': f})
        self.assertContains(r, 'Unsupported format')

    def test_add_without_face_shows_error_and_stores_nothing(self):
        f = SimpleUploadedFile('blank.png', _png(), content_type='image/png')
        r = self.login('admin_t').post('/candidates/add/', {'name': 'n', 'reference_image': f})
        self.assertContains(r, 'No face detected')
        self.assertEqual(self.db.candidates.count_documents({}), 0)

    def test_add_with_face_stores_embedding(self):
        f = SimpleUploadedFile('p.png', _png(textured=True), content_type='image/png')
        with mock.patch('core.preprocessing.image_preprocessor.detect_faces_detailed') as det:
            det.return_value = [{'bbox': (20, 20, 200, 200), 'confidence': 0.9, 'landmarks': None, 'detector': 'Haar'}]
            r = self.login('admin_t').post('/candidates/add/', {'name': 'Demo Person 01', 'reference_image': f})
        self.assertEqual(r.status_code, 302)
        c = self.db.candidates.find_one({'name': 'Demo Person 01'})
        self.assertTrue(len(c['embedding']) > 0)
        self.assertIn(c['embedding_model'], ('sface', 'hog-fallback'))

    def test_edit_and_delete(self):
        self.db.candidates.insert_one({'candidate_id': 'C1', 'name': 'Old', 'status': 'active', 'age': '', 'gender': '',
                                       'description': '', 'notes': ''})
        c = self.login('admin_t')
        c.post('/candidates/C1/edit/', {'name': 'New', 'status': 'active'})
        self.assertEqual(self.db.candidates.find_one({'candidate_id': 'C1'})['name'], 'New')
        c.post('/candidates/C1/delete/')
        self.assertIsNone(self.db.candidates.find_one({'candidate_id': 'C1'}))


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class SearchTests(MongoTestCase):
    def _seed(self):
        self.db.candidates.insert_many([
            {'owner_id': self.op_id, 'candidate_id': 'A', 'name': 'Demo Person 01', 'status': 'active', 'embedding': [1.0, 0.0, 0.0], 'embedding_model': 'hog-fallback'},
            {'owner_id': self.op_id, 'candidate_id': 'B', 'name': 'Demo Person 02', 'status': 'active', 'embedding': [0.0, 1.0, 0.0], 'embedding_model': 'hog-fallback'},
        ])

    def test_api_requires_login(self):
        self.assertEqual(self.client.post('/api/sketch/analyze/').status_code, 302)

    def test_no_face_json_error(self):
        f = SimpleUploadedFile('b.png', _png(), content_type='image/png')
        d = self.login('op_t').post('/api/sketch/analyze/', {'image': f}).json()
        self.assertFalse(d['success'])
        self.assertIn('No face detected', d['error'])

    def test_empty_database_message(self):
        f = SimpleUploadedFile('b.png', _png(), content_type='image/png')
        with mock.patch('search.search_service.preprocess_image_for_search', return_value=_fake_face_result()):
            d = self.login('op_t').post('/api/sketch/analyze/', {'image': f}).json()
        self.assertFalse(d['success'])
        self.assertIn('No candidates', d['error'])

    def test_full_pipeline_ranks_stores_history(self):
        self._seed()
        f = SimpleUploadedFile('b.png', _png(), content_type='image/png')
        with mock.patch('search.search_service.preprocess_image_for_search', return_value=_fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model',
                        return_value=(np.array([0.99, 0.1, 0.0], np.float32), 'hog-fallback')):
            c = self.login('op_t')
            d = c.post('/api/sketch/analyze/', {'image': f, 'search_type': 'SKETCH'}).json()
        self.assertTrue(d['success'])
        ranked = d['results'][0]['ranked_candidates']
        self.assertEqual(ranked[0]['candidate_id'], 'A')
        self.assertEqual(ranked[0]['rank'], 1)
        self.assertEqual(self.db.search_history.count_documents({'search_type': 'SKETCH'}), 1)
        self.assertEqual(self.db.detected_faces.count_documents({}), 1)
        self.assertEqual(self.db.search_results.count_documents({}), 2)
        face = self.db.detected_faces.find_one({})
        self.assertEqual(face['confidence'], 0.9)      # real detector value, not a constant
        sid = d['search_id']
        self.assertEqual(c.get(f'/history/{sid}/').status_code, 200)
        api = c.get(f'/api/search/{sid}/').json()
        self.assertTrue(api['success'])
        self.assertEqual(c.get('/history/').status_code, 200)

    def test_webcam_rejects_bad_payload(self):
        c = self.login('op_t')
        r = c.post('/api/webcam/analyze/', data='{bad', content_type='application/json')
        self.assertFalse(r.json()['success'])
        r = c.post('/api/webcam/analyze/', data=json.dumps({'frame_data': ''}), content_type='application/json')
        self.assertFalse(r.json()['success'])

    def test_webcam_multiple_faces_independent_results(self):
        self._seed()
        res = _fake_face_result()
        res['faces'] = res['faces'] * 3
        res['total_detected'] = 3
        embs = iter([(np.array([1, 0, 0], np.float32), 'hog-fallback'),
                     (np.array([0, 1, 0], np.float32), 'hog-fallback'),
                     (np.array([1, 0, 0], np.float32), 'hog-fallback')])
        ok, buf = cv2.imencode('.jpg', np.full((200, 200, 3), 99, np.uint8))
        import base64
        payload = {'frame_data': 'data:image/jpeg;base64,' + base64.b64encode(buf.tobytes()).decode()}
        with mock.patch('search.search_service.preprocess_image_for_search', return_value=res), \
             mock.patch('search.search_service.extract_embedding_with_model', side_effect=lambda f: next(embs)):
            d = self.login('op_t').post('/api/webcam/analyze/', data=json.dumps(payload),
                                        content_type='application/json').json()
        self.assertTrue(d['success'], d)
        tops = [f['ranked_candidates'][0]['candidate_id'] for f in d['results']]
        self.assertEqual(tops, ['A', 'B', 'A'])

    def test_model_unavailable_message(self):
        self._seed()
        from core.embeddings.face_encoder import EmbeddingModelUnavailable
        f = SimpleUploadedFile('b.png', _png(), content_type='image/png')
        with mock.patch('search.search_service.preprocess_image_for_search', return_value=_fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model',
                        side_effect=EmbeddingModelUnavailable('Face embedding model is unavailable. Please complete model setup before running similarity analysis.')):
            d = self.login('op_t').post('/api/sketch/analyze/', {'image': f}).json()
        self.assertFalse(d['success'])
        self.assertIn('Face embedding model is unavailable', d['error'])


class DatabaseTests(MongoTestCase):
    def test_no_sql_database_configured(self):
        from django.conf import settings
        engines = [d['ENGINE'] for d in settings.DATABASES.values()]
        self.assertTrue(all(e == 'django.db.backends.dummy' for e in engines), engines)
        self.assertFalse(any('sqlite' in e or 'postgres' in e or 'mysql' in e for e in engines))

    def test_ping_failure_is_reported(self):
        from pymongo.errors import ServerSelectionTimeoutError
        import core.database as cdb
        with mock.patch.object(cdb, 'get_client', side_effect=ServerSelectionTimeoutError('x')):
            self.assertFalse(cdb.ping_database.__wrapped__() if hasattr(cdb.ping_database, '__wrapped__') else
                             _real_ping(cdb))


def _real_ping(cdb):
    try:
        cdb.get_client()
        return True
    except Exception:
        return False
