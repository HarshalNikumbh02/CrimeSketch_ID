"""Pure-function tests for preprocessing, embeddings and the similarity engine."""
import unittest

import cv2
import numpy as np

from core.embeddings.face_encoder import extract_embedding, extract_embedding_with_model, active_model
from core.matching.similarity_engine import (calculate_cosine_similarity, calculate_euclidean_distance,
                                             rank_candidates)
from core.preprocessing.image_preprocessor import (detect_faces, load_image, preprocess_image_for_search,
                                                   resize_face, normalize_face)


def _pattern(kind):
    """Deterministic non-random test images (gradients / stripes)."""
    img = np.zeros((128, 128, 3), np.uint8)
    if kind == 'a':
        img[:] = np.linspace(0, 255, 128, dtype=np.uint8)[None, :, None]
    elif kind == 'b':
        img[::8] = 255
    else:
        img[:, ::8] = 255
    return img


class PreprocessingTests(unittest.TestCase):
    def test_blank_image_has_no_face(self):
        self.assertEqual(detect_faces(np.full((300, 300, 3), 127, np.uint8)), [])

    def test_pipeline_reports_no_face_without_crashing(self):
        ok, buf = cv2.imencode('.png', np.full((300, 300, 3), 127, np.uint8))
        res = preprocess_image_for_search(buf.tobytes())
        self.assertFalse(res['success'])
        self.assertIn('No face detected', res['error'])

    def test_invalid_bytes(self):
        res = preprocess_image_for_search(b'not an image')
        self.assertFalse(res['success'])

    def test_load_image_rejects_garbage(self):
        with self.assertRaises(ValueError):
            load_image(b'xx')

    def test_resize_and_normalize(self):
        f = resize_face(np.zeros((300, 200, 3), np.uint8))
        self.assertEqual(f.shape[:2], (128, 128))
        n = normalize_face(f)
        self.assertTrue(0.0 <= n.min() <= n.max() <= 1.0)


class EmbeddingTests(unittest.TestCase):
    def test_deterministic_and_normalised(self):
        e1, m1 = extract_embedding_with_model(_pattern('a'))
        e2, _ = extract_embedding_with_model(_pattern('a'))
        np.testing.assert_array_equal(e1, e2)
        self.assertAlmostEqual(float(np.linalg.norm(e1)), 1.0, places=4)
        self.assertEqual(m1, active_model())

    def test_different_inputs_give_different_embeddings(self):
        a, b = extract_embedding(_pattern('a')), extract_embedding(_pattern('b'))
        self.assertLess(calculate_cosine_similarity(a, b), 0.999)

    def test_empty_input_rejected(self):
        with self.assertRaises(ValueError):
            extract_embedding(np.zeros((0, 0, 3), np.uint8))


class SimilarityTests(unittest.TestCase):
    def setUp(self):
        self.q = np.array([1, 0, 0, 0], np.float32)
        self.cands = [
            {'candidate_id': 'far', 'name': 'Far', 'embedding': [0, 1, 0, 0]},
            {'candidate_id': 'near', 'name': 'Near', 'embedding': [0.9, 0.1, 0, 0]},
            {'candidate_id': 'same', 'name': 'Same', 'embedding': [1, 0, 0, 0]},
            {'candidate_id': 'noemb', 'name': 'None'},
            {'candidate_id': 'badlen', 'name': 'Bad', 'embedding': [1, 0]},
        ]

    def test_metrics(self):
        self.assertAlmostEqual(calculate_cosine_similarity([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(calculate_cosine_similarity([1, 0], [0, 1]), 0.0)
        self.assertAlmostEqual(calculate_euclidean_distance([0, 0], [3, 4]), 5.0)

    def test_ranking_order_and_skips(self):
        res = rank_candidates(self.q, self.cands, 'cosine', top_k=10)
        self.assertEqual([r['candidate_id'] for r in res], ['same', 'near', 'far'])
        self.assertEqual([r['rank'] for r in res], [1, 2, 3])
        self.assertEqual(res[0]['similarity_score'], 100.0)
        self.assertEqual(res[2]['similarity_score'], 0.0)

    def test_top_k(self):
        self.assertEqual(len(rank_candidates(self.q, self.cands, 'cosine', top_k=2)), 2)

    def test_euclidean_ranking(self):
        res = rank_candidates(self.q, self.cands, 'euclidean', top_k=3)
        self.assertEqual(res[0]['candidate_id'], 'same')
        self.assertEqual(res[0]['distance'], 0.0)

    def test_model_mismatch_never_compared(self):
        c = [{'candidate_id': 'x', 'name': 'x', 'embedding': [1, 0, 0, 0], 'embedding_model': 'sface'}]
        self.assertEqual(rank_candidates(self.q, c, 'cosine', model_name='hog-fallback'), [])

    def test_empty_inputs(self):
        self.assertEqual(rank_candidates(self.q, [], 'cosine'), [])
        self.assertEqual(rank_candidates(np.array([]), self.cands), [])
