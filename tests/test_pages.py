"""Smoke tests: every page renders for an authorised user."""
from datetime import datetime
from tests.base import MongoTestCase

PAGES = ['/dashboard/', '/search/sketch/', '/search/live/', '/candidates/', '/candidates/add/', '/history/',
         '/analytics/', '/help/', '/about/', '/profile/', '/settings/']


class PageTests(MongoTestCase):
    def test_pages_render_empty_db(self):
        c = self.login('admin_t')
        for url in PAGES + ['/evaluation/']:
            self.assertEqual(c.get(url).status_code, 200, url)

    def test_pages_render_with_data(self):
        self.db.search_history.insert_one({'search_id': 'S1', 'search_type': 'WEBCAM', 'user': 'admin_t',
                                           'created_at': datetime.utcnow(), 'processing_time': 0.5,
                                           'face_count': 2, 'status': 'completed'})
        self.db.search_results.insert_one({'search_id': 'S1', 'detected_face_id': 'F1', 'candidate_id': 'C1',
                                           'similarity_score': 83.2, 'distance': 0.3, 'rank': 1})
        self.db.candidates.insert_one({'candidate_id': 'C1', 'name': 'Demo Person 01', 'status': 'active',
                                       'embedding': [1.0], 'created_at': datetime.utcnow()})
        c = self.login('admin_t')
        for url in PAGES + ['/evaluation/', '/candidates/C1/', '/candidates/C1/edit/', '/history/S1/']:
            self.assertEqual(c.get(url).status_code, 200, url)

    def test_disclaimer_present_on_result_pages(self):
        c = self.login('op_t')
        self.assertContains(c.get('/help/'), 'do not constitute identity verification')
        self.assertContains(c.get('/search/live/'), 'do not constitute identity verification')
