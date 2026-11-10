"""Calibration maths, sketch-vs-photo thresholds, margin, and the evaluation/apply flow."""
import os
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from django.test import override_settings

from evaluation import calibration as cal
from core.matching.similarity_engine import default_threshold
from tests.base import MongoTestCase
from tests.test_candidates_search import _fake_face_result
from tests.test_live import _jpeg


class CalibrationMathTests(MongoTestCase):
    def test_threshold_at_zero_fmr_is_just_above_max_impostor(self):
        imp = [0.1, 0.2, 0.15, 0.3, 0.05]
        t = cal.threshold_at_fmr(imp, 0.0)
        self.assertGreater(t, 0.3)
        self.assertEqual(cal.fmr(imp, t), 0.0)

    def test_threshold_at_one_percent_fmr(self):
        imp = [i / 100 for i in range(100)]                    # 0.00 .. 0.99
        t = cal.threshold_at_fmr(imp, 0.01)
        self.assertLessEqual(cal.fmr(imp, t), 0.01)
        self.assertGreater(cal.fmr(imp, t - 0.011), 0.01)      # and it is the smallest such threshold

    def test_eer_threshold_known_answer(self):
        t, eer = cal.eer_threshold([0.5, 0.6, 0.7, 0.8], [0.1, 0.2, 0.3, 0.55])
        self.assertEqual((t, eer), (0.55, 0.25))

    def test_rates(self):
        self.assertEqual(cal.fmr([0.1, 0.5, 0.9, 0.9], 0.5), 0.75)
        self.assertEqual(cal.fnmr([0.1, 0.5, 0.9, 0.9], 0.5), 0.25)

    def test_summary_flags_small_samples_and_handles_empty(self):
        s = cal.summarize([0.6, 0.5], [0.1, 0.2, 0.3])
        self.assertFalse(s['reliable'])
        self.assertEqual((s['genuine_n'], s['impostor_n']), (2, 3))
        e = cal.summarize([], [])
        self.assertIsNone(e['thr_fmr_1'])
        self.assertIsNone(e['eer_threshold'])
        self.assertFalse(e['reliable'])

    def test_summary_reliable_with_enough_data_and_strict_threshold_beats_impostors(self):
        gen = [0.35 + 0.005 * i for i in range(40)]
        imp = [0.15 * i / 119 for i in range(120)]
        s = cal.summarize(gen, imp)
        self.assertTrue(s['reliable'])
        self.assertLessEqual(cal.fmr(imp, s['thr_fmr_1']), 0.01)
        self.assertGreaterEqual(s['thr_fmr_1'], s['thr_fmr_5'])   # stricter target -> higher threshold
        self.assertEqual(s['kept_fmr_1'], 100.0)


class SketchThresholdTests(MongoTestCase):
    def _search(self, search_type, query):
        with mock.patch('search.search_service.preprocess_image_for_search', side_effect=lambda *a, **k: _fake_face_result()), \
             mock.patch('search.search_service.extract_embedding_with_model', return_value=(np.array(query, np.float32), 'hog-fallback')):
            return self.login('op_t').post('/api/sketch/analyze/', {'image': _jpeg(), 'search_type': search_type}).json()

    def setUp(self):
        super().setUp()
        self.db.candidates.insert_one({'owner_id': self.op_id, 'candidate_id': 'A', 'name': 'Demo Person 01', 'status': 'active',
                                       'embedding': [1.0, 0.0, 0.0], 'embedding_model': 'hog-fallback'})
        self.q45 = [0.45, float(np.sqrt(1 - 0.45 ** 2)), 0.0]          # cosine 0.45 with the candidate

    def test_sketch_default_is_lower_than_photo_default(self):
        self.assertLess(default_threshold('sface', sketch=True), default_threshold('sface'))
        self.assertAlmostEqual(default_threshold('sface', sketch=True), 0.29)

    def test_same_score_is_unknown_as_photo_but_match_as_sketch(self):
        photo = self._search('IMAGE', self.q45)['results'][0]
        sketch = self._search('SKETCH', self.q45)['results'][0]
        self.assertEqual(photo['match_status'], 'unknown')             # 0.45 < 0.50
        self.assertEqual(sketch['match_status'], 'match')              # 0.45 >= 0.40
        self.assertEqual(sketch['threshold_pct'], 40.0)

    def test_admin_sketch_threshold_overrides_default_only_for_sketches(self):
        self.db.system_settings.insert_one({'key': 'main', 'sketch_threshold': 0.9, 'match_threshold': 0.2})
        self.assertEqual(self._search('SKETCH', self.q45)['results'][0]['match_status'], 'unknown')
        self.assertEqual(self._search('IMAGE', self.q45)['results'][0]['match_status'], 'match')

    def test_settings_page_saves_and_validates_sketch_threshold(self):
        c = self.login('admin_t')
        base = {'top_k': '5', 'max_webcam_faces': '10', 'similarity_metric': 'cosine', 'system_name': 'X', 'match_threshold': ''}
        c.post('/settings/', dict(base, sketch_threshold='0.31'))
        self.assertEqual(self.db.system_settings.find_one({'key': 'main'})['sketch_threshold'], 0.31)
        c.post('/settings/', dict(base, sketch_threshold='9'))
        self.assertEqual(self.db.system_settings.find_one({'key': 'main'})['sketch_threshold'], 0.31)
        c.post('/settings/', dict(base, sketch_threshold=''))
        self.assertIsNone(self.db.system_settings.find_one({'key': 'main'})['sketch_threshold'])

    def test_margin_is_stored_and_shown(self):
        self.db.candidates.insert_one({'owner_id': self.op_id, 'candidate_id': 'B', 'name': 'Demo Person 02', 'status': 'active',
                                       'embedding': [0.0, 1.0, 0.0], 'embedding_model': 'hog-fallback'})
        d = self._search('SKETCH', [1.0, 0.05, 0.0])
        face = self.db.detected_faces.find_one({'search_id': d['search_id']})
        self.assertAlmostEqual(face['margin'], 94.9, places=1)
        self.assertAlmostEqual(d['results'][0]['margin'], 94.9, places=1)

    def test_margin_is_none_with_a_single_candidate(self):
        d = self._search('SKETCH', [1.0, 0.0, 0.0])
        self.assertIsNone(d['results'][0]['margin'])


EVAL = tempfile.mkdtemp()


@override_settings(BASE_DIR=Path(EVAL))
class EvaluationCalibrationTests(MongoTestCase):
    SHADES = {'q1.jpg': 10, 'q2.jpg': 20, 'q3.jpg': 30, 'q4.jpg': 40}
    EMB = {10: [0.9, 0.1, 0.0], 20: [0.8, 0.2, 0.0], 30: [0.1, 0.9, 0.0], 40: [0.2, 0.8, 0.0]}

    def setUp(self):
        super().setUp()
        shutil.rmtree(os.path.join(EVAL, 'eval_dataset'), ignore_errors=True)
        for cid, files in (('C1', ['q1.jpg', 'q2.jpg']), ('C2', ['q3.jpg', 'q4.jpg'])):
            os.makedirs(os.path.join(EVAL, 'eval_dataset', cid), exist_ok=True)
            for f in files:
                cv2.imwrite(os.path.join(EVAL, 'eval_dataset', cid, f), np.full((20, 20, 3), 99, np.uint8))
            self.db.candidates.insert_one({'candidate_id': cid, 'name': cid, 'status': 'active',
                                           'embedding': [1.0, 0.0, 0.0] if cid == 'C1' else [0.0, 1.0, 0.0],
                                           'embedding_model': 'hog-fallback'})

    def _run(self, kind):
        def prep(path, max_faces=1):
            shade = self.SHADES[os.path.basename(path)]
            return {'success': True, 'faces': [{'face_bgr': np.full((8, 8, 3), shade, np.uint8)}]}

        def emb(face):
            return np.array(self.EMB[int(face[0, 0, 0])], np.float32), 'hog-fallback'
        with mock.patch('evaluation.views.preprocess_image_for_search', side_effect=prep), \
             mock.patch('evaluation.views.extract_embedding_with_model', side_effect=emb):
            return self.login('admin_t').post('/evaluation/run/', {'eval_name': 'cal', 'query_kind': kind})

    def test_run_collects_genuine_and_impostor_scores(self):
        self._run('sketch')
        run = self.db.evaluation_runs.find_one({'name': 'cal'})
        c = run['calibration']
        self.assertEqual((run['query_count'], run['query_kind'], run['top_1_accuracy']), (4, 'sketch', 100.0))
        self.assertEqual((c['genuine_n'], c['impostor_n']), (4, 4))
        self.assertGreater(c['genuine_min'], c['impostor_max'])             # data are perfectly separable
        self.assertGreater(c['thr_fmr_1'], c['impostor_max'])
        self.assertEqual(c['kept_fmr_1'], 100.0)
        self.assertFalse(c['reliable'])                                    # only 4 + 4 comparisons

    def test_page_shows_calibration_card_with_apply_buttons(self):
        self._run('sketch')
        r = self.login('admin_t').get('/evaluation/')
        for text in ['Threshold calibration', 'Strict', 'Balanced', 'Equal error rate', 'Apply as sketch threshold', 'rough']:
            self.assertContains(r, text)

    def test_apply_threshold(self):
        c = self.login('admin_t')
        c.post('/evaluation/apply-threshold/', {'kind': 'sketch', 'value': '0.31'})
        self.assertEqual(self.db.system_settings.find_one({'key': 'main'})['sketch_threshold'], 0.31)
        c.post('/evaluation/apply-threshold/', {'kind': 'photo', 'value': '0.42'})
        s = self.db.system_settings.find_one({'key': 'main'})
        self.assertEqual((s['match_threshold'], s['sketch_threshold']), (0.42, 0.31))
        c.post('/evaluation/apply-threshold/', {'kind': 'sketch', 'value': '7'})          # invalid: ignored
        c.post('/evaluation/apply-threshold/', {'kind': 'sketch', 'value': 'abc'})
        self.assertEqual(self.db.system_settings.find_one({'key': 'main'})['sketch_threshold'], 0.31)

    def test_operator_cannot_apply_threshold(self):
        self.login('op_t').post('/evaluation/apply-threshold/', {'kind': 'sketch', 'value': '0.31'})
        self.assertIsNone(self.db.system_settings.find_one({'key': 'main'}))


def tearDownModule():
    shutil.rmtree(EVAL, ignore_errors=True)
