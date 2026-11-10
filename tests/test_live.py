"""Landing page, continuous live-stream endpoint and YOLO detector selection."""
import os
from unittest import mock

import cv2
import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile

from core.preprocessing import yolo_detector, image_preprocessor as prep
from search import search_service
from tests.base import MongoTestCase
from tests.test_candidates_search import _fake_face_result


def _jpeg(textured=True):
    img = np.full((240, 320, 3), 100, np.uint8)
    if textured:
        img[::6] = 200
    return SimpleUploadedFile('f.jpg', cv2.imencode('.jpg', img)[1].tobytes(), content_type='image/jpeg')


class LandingTests(MongoTestCase):
    def test_landing_is_public_and_has_disclaimer(self):
        r = self.client.get('/')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Sign in')
        self.assertContains(r, 'do not constitute identity verification')

    def test_landing_shows_dashboard_link_when_logged_in(self):
        r = self.login('op_t').get('/')
        self.assertContains(r, 'Open dashboard')

    def test_login_page_has_no_default_credentials(self):
        self.assertNotContains(self.client.get('/login/'), 'admin1234')


class StreamTests(MongoTestCase):
    def setUp(self):
        super().setUp()
        search_service._last_persist.clear()
        self.db.candidates.insert_many([
            {'owner_id': self.op_id, 'candidate_id': 'A', 'name': 'Demo Person 01', 'status': 'active', 'embedding': [1.0, 0.0, 0.0], 'embedding_model': 'hog-fallback'},
            {'owner_id': self.op_id, 'candidate_id': 'B', 'name': 'Demo Person 02', 'status': 'active', 'embedding': [0.0, 1.0, 0.0], 'embedding_model': 'hog-fallback'},
        ])
        self.patches = [
            mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()),
            mock.patch('search.search_service.extract_embedding_with_model',
                       return_value=(np.array([1.0, 0.05, 0.0], np.float32), 'hog-fallback')),
        ]
        for p in self.patches:
            p.start(); self.addCleanup(p.stop)

    def test_requires_login(self):
        self.assertEqual(self.client.post('/api/webcam/stream/').status_code, 302)

    def test_rejects_missing_and_bad_frames(self):
        c = self.login('op_t')
        self.assertFalse(c.post('/api/webcam/stream/').json()['success'])
        bad = SimpleUploadedFile('f.jpg', b'garbage', content_type='image/jpeg')
        self.assertFalse(c.post('/api/webcam/stream/', {'frame': bad}).json()['success'])

    def test_returns_boxes_and_top3_without_storing_anything(self):
        d = self.login('op_t').post('/api/webcam/stream/', {'frame': _jpeg(), 'match': '1', 'persist': '0'}).json()
        self.assertTrue(d['success'])
        self.assertEqual(len(d['faces']), 1)
        self.assertEqual(d['faces'][0]['bbox'], [1, 2, 3, 4])
        self.assertEqual(d['faces'][0]['ranked_candidates'][0]['candidate_id'], 'A')
        self.assertTrue(d['matched'])
        self.assertFalse(d['persisted'])
        self.assertEqual(self.db.search_history.count_documents({}), 0)   # nothing stored by default
        self.assertEqual(self.db.detected_faces.count_documents({}), 0)

    def test_detection_only_mode(self):
        d = self.login('op_t').post('/api/webcam/stream/', {'frame': _jpeg(), 'match': '0'}).json()
        self.assertTrue(d['success'])
        self.assertEqual(d['faces'][0]['ranked_candidates'], [])
        self.assertFalse(d['matched'])

    def test_persist_is_throttled(self):
        c = self.login('op_t')
        first = c.post('/api/webcam/stream/', {'frame': _jpeg(), 'persist': '1'}).json()
        second = c.post('/api/webcam/stream/', {'frame': _jpeg(), 'persist': '1'}).json()
        self.assertTrue(first['persisted'])
        self.assertFalse(second['persisted'])
        self.assertEqual(self.db.search_history.count_documents({'search_type': 'WEBCAM'}), 1)

    def test_candidate_cache_is_invalidated_on_change(self):
        c = self.login('op_t')
        c.post('/api/webcam/stream/', {'frame': _jpeg()})          # primes cache with 2 candidates
        self.db.candidates.delete_many({})
        search_service.invalidate_cache()
        d = c.post('/api/webcam/stream/', {'frame': _jpeg()}).json()
        self.assertFalse(d['matched'])

    def test_model_unavailable_is_reported(self):
        from core.embeddings.face_encoder import EmbeddingModelUnavailable
        with mock.patch('search.search_service.extract_embedding_with_model',
                        side_effect=EmbeddingModelUnavailable('Face embedding model is unavailable.')):
            d = self.login('op_t').post('/api/webcam/stream/', {'frame': _jpeg()}).json()
        self.assertFalse(d['success'])
        self.assertIn('unavailable', d['error'])


class NoFaceStreamTests(MongoTestCase):
    def test_no_face_is_not_an_error_in_live_mode(self):
        flat = SimpleUploadedFile('f.jpg', cv2.imencode('.jpg', np.full((240, 320, 3), 120, np.uint8))[1].tobytes())
        with mock.patch.dict(os.environ, {'FACE_DETECTOR': 'haar'}):
            d = self.login('op_t').post('/api/webcam/stream/', {'frame': flat}).json()
        self.assertTrue(d['success'])
        self.assertEqual(d['faces'], [])


class _FakeTensor:
    def __init__(self, a): self.a = np.array(a, dtype=np.float32)
    def cpu(self): return self
    def numpy(self): return self.a


class _FakeResult:
    def __init__(self):
        self.boxes = mock.Mock(xyxy=_FakeTensor([[10, 20, 110, 140], [5, 5, 15, 15]]), conf=_FakeTensor([0.91, 0.99]))


class YoloTests(MongoTestCase):
    def setUp(self):
        super().setUp()
        yolo_detector._failed = False
        yolo_detector._model = None
        self.addCleanup(lambda: (setattr(yolo_detector, '_model', None), setattr(yolo_detector, '_failed', False)))

    def test_unavailable_without_weights(self):
        with mock.patch.dict(os.environ, {'YOLO_FACE_MODEL': '/nonexistent/x.pt'}):
            self.assertFalse(yolo_detector.is_available())

    def test_detect_parses_boxes_and_drops_tiny(self):
        fake = mock.Mock(); fake.predict.return_value = [_FakeResult()]
        with mock.patch.object(yolo_detector, '_load', return_value=fake):
            out = yolo_detector.detect(np.zeros((200, 200, 3), np.uint8))
        self.assertEqual(len(out), 1)                     # the 10x10 box is ignored
        self.assertEqual(out[0]['bbox'], (10, 20, 100, 120))
        self.assertAlmostEqual(out[0]['confidence'], 0.91, places=2)
        self.assertEqual(out[0]['detector'], 'YOLOv8-face')

    def test_preprocessor_prefers_yolo_when_available(self):
        det = [{'bbox': (10, 20, 100, 120), 'confidence': 0.9, 'landmarks': None, 'detector': 'YOLOv8-face'}]
        with mock.patch.object(yolo_detector, 'is_available', return_value=True), \
             mock.patch.object(yolo_detector, 'detect', return_value=det):
            self.assertEqual(prep.detect_faces_detailed(np.zeros((200, 200, 3), np.uint8)), det)
            self.assertEqual(prep.detector_name(), 'YOLOv8-face')

    def test_falls_back_when_yolo_fails(self):
        with mock.patch.object(yolo_detector, 'is_available', return_value=True), \
             mock.patch.object(yolo_detector, 'detect', side_effect=RuntimeError('boom')):
            self.assertEqual(prep.detect_faces_detailed(np.full((200, 200, 3), 120, np.uint8)), [])

    def test_env_can_force_haar(self):
        with mock.patch.dict(os.environ, {'FACE_DETECTOR': 'haar'}), \
             mock.patch.object(yolo_detector, 'is_available', return_value=True):
            self.assertEqual(prep.detector_name(), 'Haar cascade')


class FaviconTests(MongoTestCase):
    def test_root_favicon_redirects_to_static(self):
        r = self.client.get('/favicon.ico')
        self.assertEqual(r.status_code, 301)
        self.assertIn('images/favicon.ico', r['Location'])

    def test_pages_link_the_favicon(self):
        for url in ['/', '/login/']:
            self.assertContains(self.client.get(url), 'images/favicon.svg')
        self.assertContains(self.login('op_t').get('/dashboard/'), 'images/favicon.svg')

    def test_icon_files_exist_and_are_valid(self):
        from django.conf import settings
        base = settings.BASE_DIR / 'static' / 'images'
        for name in ['favicon.svg', 'favicon.ico', 'favicon-32.png', 'apple-touch-icon.png']:
            self.assertGreater((base / name).stat().st_size, 100, name)
        self.assertEqual((base / 'favicon.ico').read_bytes()[:4], b'\x00\x00\x01\x00')
        self.assertIsNotNone(cv2.imread(str(base / 'favicon-32.png')))


class LanAccessTests(MongoTestCase):
    def test_lan_ips_helper_returns_plain_ipv4_strings(self):
        import config.settings as cs
        ips = cs._lan_ips()
        self.assertTrue(all(isinstance(i, str) and not i.startswith('127.') for i in ips))

    def test_debug_allows_detected_lan_ips(self):
        import config.settings as cs
        if cs.DEBUG:
            for ip in cs._lan_ips():
                self.assertIn(ip, cs.ALLOWED_HOSTS)

    def test_production_does_not_auto_allow(self):
        import subprocess, sys, os
        env = dict(os.environ, DEBUG='False', ALLOWED_HOSTS='example.com', SECRET_KEY='x')
        code = "import config.settings as c; print(c.ALLOWED_HOSTS)"
        out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env,
                             cwd=str(__import__('django').conf.settings.BASE_DIR)).stdout.strip()
        self.assertEqual(out, "['example.com']")


class MatchStatusTests(MongoTestCase):
    """'match' / 'unknown' / 'unmatched' classification and the threshold setting."""

    def _stream(self, query, match='1'):
        search_service._last_persist.clear()
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model',
                        return_value=(np.array(query, np.float32), 'hog-fallback')):
            return self.login('op_t').post('/api/webcam/stream/', {'frame': _jpeg(), 'match': match}).json()

    def setUp(self):
        super().setUp()
        self.db.candidates.insert_many([
            {'owner_id': self.op_id, 'candidate_id': 'A', 'name': 'Demo Person 01', 'status': 'active', 'embedding': [1.0, 0.0, 0.0], 'embedding_model': 'hog-fallback'},
            {'owner_id': self.op_id, 'candidate_id': 'B', 'name': 'Demo Person 02', 'status': 'active', 'embedding': [0.0, 1.0, 0.0], 'embedding_model': 'hog-fallback'},
        ])

    def test_unit_annotate(self):
        from core.matching.similarity_engine import annotate_matches, default_threshold
        r = [{'cosine': 0.9}, {'cosine': 0.2}]
        self.assertEqual(annotate_matches(r, 0.5), 'match')
        self.assertEqual([x['is_match'] for x in r], [True, False])
        self.assertEqual(annotate_matches([{'cosine': 0.3}], 0.5), 'unknown')
        self.assertEqual(annotate_matches([], 0.5), 'unmatched')
        self.assertAlmostEqual(default_threshold('sface'), 0.363)

    def test_similar_face_is_a_match(self):
        f = self._stream([1.0, 0.05, 0.0])['faces'][0]
        self.assertEqual(f['match_status'], 'match')
        self.assertTrue(f['ranked_candidates'][0]['is_match'])

    def test_dissimilar_face_is_unknown(self):
        f = self._stream([0.0, 0.0, 1.0])['faces'][0]            # orthogonal to every reference
        self.assertEqual(f['match_status'], 'unknown')
        self.assertFalse(f['ranked_candidates'][0]['is_match'])
        self.assertEqual(f['threshold_pct'], 50.0)

    def test_matching_off_is_unmatched(self):
        self.assertEqual(self._stream([1, 0, 0], match='0')['faces'][0]['match_status'], 'unmatched')

    def test_empty_reference_db_is_unmatched(self):
        self.db.candidates.delete_many({})
        search_service.invalidate_cache()
        self.assertEqual(self._stream([1, 0, 0])['faces'][0]['match_status'], 'unmatched')

    def test_admin_threshold_overrides_default(self):
        self.db.system_settings.insert_one({'key': 'main', 'match_threshold': 0.999})
        search_service.invalidate_cache()
        self.assertEqual(self._stream([1.0, 0.05, 0.0])['faces'][0]['match_status'], 'unknown')  # cos≈0.9988 < 0.999

    def test_settings_page_saves_and_validates_threshold(self):
        c = self.login('admin_t')
        base = {'top_k': '5', 'max_webcam_faces': '10', 'similarity_metric': 'cosine', 'system_name': 'X'}
        c.post('/settings/', dict(base, match_threshold='0.42'))
        self.assertEqual(self.db.system_settings.find_one({'key': 'main'})['match_threshold'], 0.42)
        c.post('/settings/', dict(base, match_threshold='5'))                      # invalid -> unchanged
        self.assertEqual(self.db.system_settings.find_one({'key': 'main'})['match_threshold'], 0.42)
        c.post('/settings/', dict(base, match_threshold=''))                       # blank -> automatic
        self.assertIsNone(self.db.system_settings.find_one({'key': 'main'})['match_threshold'])

    def test_sketch_results_page_says_unknown_face(self):
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model',
                        return_value=(np.array([0, 0, 1], np.float32), 'hog-fallback')):
            r = self.login('op_t').post('/search/sketch/', {'sketch_image': _jpeg(), 'search_type': 'IMAGE'})
        self.assertContains(r, 'Unknown face')
        self.assertContains(r, 'below threshold')

    def test_full_search_stores_status_in_history(self):
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model',
                        return_value=(np.array([0, 0, 1], np.float32), 'hog-fallback')):
            d = self.login('op_t').post('/api/sketch/analyze/', {'image': _jpeg()}).json()
        face = self.db.detected_faces.find_one({'search_id': d['search_id']})
        self.assertEqual(face['match_status'], 'unknown')
        self.assertTrue(all(r['is_match'] is False for r in self.db.search_results.find({'search_id': d['search_id']})))
        self.assertContains(self.login('op_t').get(f"/history/{d['search_id']}/"), 'Unknown face')


_DET = {'bbox': (10, 20, 100, 120), 'confidence': 0.8, 'landmarks': None, 'detector': 'Haar'}


class DetectorChainTests(MongoTestCase):
    """A detector that finds nothing (e.g. a photo-trained net on a pencil sketch) must not end the search."""

    def _blank(self):
        return np.full((200, 200, 3), 120, np.uint8)

    def test_empty_yolo_and_yunet_fall_through_to_haar(self):
        class Empty:
            def detect(self, img): return (None, None)
        with mock.patch.object(yolo_detector, 'is_available', return_value=True), \
             mock.patch.object(yolo_detector, 'detect', return_value=[]), \
             mock.patch.object(prep, '_get_yunet', return_value=Empty()), \
             mock.patch.dict(prep._STEPS, {'haar': lambda img, s: (lambda: [dict(_DET)])}):
            out = prep.detect_faces_detailed(self._blank())
        self.assertEqual([d['detector'] for d in out], ['Haar'])

    def test_failing_detector_hands_over_to_next(self):
        with mock.patch.object(yolo_detector, 'is_available', return_value=True), \
             mock.patch.object(yolo_detector, 'detect', side_effect=RuntimeError('boom')), \
             mock.patch.dict(prep._STEPS, {'haar': lambda img, s: (lambda: [dict(_DET)])}):
            self.assertEqual(len(prep.detect_faces_detailed(self._blank())), 1)

    def test_all_empty_returns_nothing(self):
        with mock.patch.dict(prep._STEPS, {'haar': lambda img, s: (lambda: [])}):
            self.assertEqual(prep.detect_faces_detailed(self._blank()), [])

    def test_sensitive_mode_lowers_yolo_cutoff(self):
        with mock.patch.object(yolo_detector, 'is_available', return_value=True), \
             mock.patch.object(yolo_detector, 'detect', return_value=[]) as y, \
             mock.patch.dict(prep._STEPS, {'haar': lambda img, s: (lambda: [])}):
            prep.detect_faces_detailed(self._blank())
            prep.detect_faces_detailed(self._blank(), sensitive=True)
        self.assertEqual([c.kwargs['conf'] for c in y.call_args_list], [0.4, 0.15])

    def test_image_search_retries_with_sensitive_pass(self):
        calls = []
        def fake(img, sensitive=False):
            calls.append(sensitive)
            return [dict(_DET)] if sensitive else []
        ok, buf = cv2.imencode('.png', self._blank())
        with mock.patch.object(prep, 'detect_faces_detailed', side_effect=fake):
            res = prep.preprocess_image_for_search(buf.tobytes())
        self.assertTrue(res['success'])
        self.assertEqual(calls, [False, True])

    def test_no_sensitive_retry_when_disabled(self):
        ok, buf = cv2.imencode('.png', self._blank())
        with mock.patch.object(prep, 'detect_faces_detailed', return_value=[]) as d:
            res = prep.preprocess_image_for_search(buf.tobytes(), sensitive_retry=False)
        self.assertFalse(res['success'])
        self.assertTrue(res['no_face'])
        self.assertEqual(d.call_count, 1)

    def test_live_frames_do_not_use_sensitive_retry(self):
        with mock.patch('search.search_service.preprocess_image_for_search',
                        return_value={'success': False, 'no_face': True, 'error': 'x', 'faces': []}) as p:
            search_service.analyze_live_frame(self._blank(), None, match=False)
        self.assertFalse(p.call_args.kwargs['sensitive_retry'])


class WordingTests(MongoTestCase):
    def test_no_academic_wording_in_pages(self):
        c = self.login('admin_t')
        for url in ['/', '/login/', '/dashboard/', '/help/', '/about/', '/search/sketch/', '/search/live/', '/candidates/']:
            html = c.get(url).content.decode().lower()
            self.assertNotIn('academic', html, url)
            self.assertNotIn('research demonstration', html, url)

    def test_accuracy_notice_still_present(self):
        for url in ['/help/', '/search/sketch/', '/search/live/']:
            self.assertContains(self.login('op_t').get(url), 'do not constitute identity verification')


class YoloStatusTests(MongoTestCase):
    """The dashboard must say exactly what is missing for YOLO, and the download URL must be the real one."""

    def _summary(self, detector, **st):
        from dashboard import views as dv
        base = {'package': False, 'weights': False, 'failed': False, 'path': 'x'}
        with mock.patch.object(dv.yolo_detector, 'status', return_value=dict(base, **st)):
            return dv.yolo_summary(detector)

    def test_both_missing(self):
        label, dot, hint = self._summary('YuNet')
        self.assertEqual((label, dot), ('Not installed', 'off'))
        self.assertIn('pip install -r requirements-yolo.txt', hint)
        self.assertIn('download_models', hint)

    def test_only_weights_missing(self):
        label, _, hint = self._summary('YuNet', package=True)
        self.assertEqual(label, 'Weights missing')
        self.assertIn('download_models', hint)
        self.assertNotIn('pip install', hint)

    def test_only_package_missing(self):
        label, _, hint = self._summary('YuNet', weights=True)
        self.assertEqual(label, 'Package missing')
        self.assertIn('pip install -r requirements-yolo.txt', hint)
        self.assertNotIn('download_models', hint)

    def test_ready_but_not_selected(self):
        label, _, hint = self._summary('Haar cascade', package=True, weights=True)
        self.assertEqual(label, 'Installed, not selected')
        self.assertIn('FACE_DETECTOR', hint)

    def test_failed_to_load(self):
        label, dot, _ = self._summary('YuNet', package=True, weights=True, failed=True)
        self.assertEqual((label, dot), ('Failed to load', 'warn'))

    def test_active(self):
        self.assertEqual(self._summary('YOLOv8-face', package=True, weights=True), ('Active', 'ok', ''))

    def test_dashboard_page_shows_the_hint(self):
        from dashboard import views as dv
        with mock.patch.object(dv.yolo_detector, 'status', return_value={'package': False, 'weights': False, 'failed': False, 'path': 'x'}):
            r = self.login('admin_t').get('/dashboard/')
        self.assertContains(r, 'Not installed')
        self.assertContains(r, 'pip install -r requirements-yolo.txt')

    def test_download_url_is_the_real_release_tag(self):
        from core.management.commands.download_models import MODELS
        urls = MODELS['yolov8n-face.pt']
        self.assertTrue(all('/releases/download/1.0.0/yolov8n-face.pt' in u for u in urls))
        self.assertFalse(any('v0.0.0' in u for u in urls))
