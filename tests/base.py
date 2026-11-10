"""Shared test helpers: an in-memory MongoDB (mongomock) replaces the real server."""
from unittest import mock

import mongomock
from django.test import TestCase, Client

from accounts.mongo_auth import create_user


class MongoTestCase(TestCase):
    databases = set()

    def setUp(self):
        from search.search_service import invalidate_cache
        invalidate_cache()
        self.db = mongomock.MongoClient()['crimesketch_test']
        patches = [
            mock.patch('core.database.get_db', lambda: self.db),
            mock.patch('core.database.get_collection', lambda n: self.db[n]),
            mock.patch('core.database.ping_database', lambda: True),
        ]
        # modules that did `from core.database import ...` hold their own references
        for mod in ['accounts.mongo_auth', 'accounts.views', 'candidates.views', 'search.search_service',
                    'search.views', 'history.views', 'analytics.views', 'evaluation.views', 'dashboard.views']:
            patches.append(mock.patch(f'{mod}.get_collection', lambda n: self.db[n], create=True))
        for mod in ['accounts.views', 'dashboard.views']:
            patches.append(mock.patch(f'{mod}.ping_database', lambda: True, create=True))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.admin = create_user('admin_t', 'password123', 'a@x.io', 'admin')
        self.operator = create_user('op_t', 'password123', 'o@x.io', 'operator')
        self.admin_id, self.op_id = self.admin['user_id'], self.operator['user_id']

    def login(self, username):
        c = Client()
        r = c.post('/login/', {'username': username, 'password': 'password123'})
        assert r.status_code == 302, 'login failed'
        return c
