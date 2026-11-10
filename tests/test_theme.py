"""The black theme: every page type is marked dark, and the stylesheet stays self-consistent."""
import re
import unittest
from datetime import datetime

from django.conf import settings
from django.test import Client

from tests.base import MongoTestCase

CSS = (settings.BASE_DIR / 'static' / 'css' / 'main.css').read_text()


class ThemeMarkupTests(MongoTestCase):
    def test_every_page_layout_declares_dark_mode_and_a_dark_browser_colour(self):
        c = self.login('admin_t')
        for url, client in (('/', Client()), ('/login/', Client()), ('/dashboard/', c), ('/search/sketch/', c),
                            ('/search/live/', c), ('/candidates/', c), ('/history/', c), ('/analytics/', c),
                            ('/evaluation/', c), ('/users/', c), ('/help/', c), ('/about/', c), ('/settings/', c)):
            html = client.get(url).content.decode()
            self.assertIn('data-bs-theme="dark"', html, url)
            self.assertIn('content="#09090b"', html, url)
            self.assertNotIn('content="#0f0f10"', html, url)

    def test_no_light_only_bootstrap_utilities_remain_in_templates(self):
        for path in (settings.BASE_DIR / 'templates').rglob('*.html'):
            text = path.read_text()
            for bad in ('bg-white', 'bg-light', 'text-dark', 'btn-light', 'border-light'):
                self.assertNotRegex(text, r'\b' + bad + r'\b', f'{path.name}: {bad}')

    def test_landing_face_illustration_follows_the_theme_colour(self):
        html = Client().get('/').content.decode()
        self.assertIn('stroke="currentColor"', html)
        self.assertNotIn('#0f0f10', html)

    def test_chart_colours_are_readable_on_black(self):
        self.db.search_history.insert_one({'search_id': 'S1', 'search_type': 'IMAGE', 'user': 'admin_t',
                                           'created_at': datetime.utcnow(), 'processing_time': 0.3, 'status': 'completed'})
        html = self.login('admin_t').get('/analytics/').content.decode()      # charts only render when there is data
        self.assertIn('Chart.defaults.color', html)
        self.assertIn('Chart.defaults.borderColor', html)
        self.assertNotIn('#14284b', html)                                      # the old navy bars (invisible on black)


class StylesheetTests(unittest.TestCase):
    def test_every_css_variable_used_is_defined(self):
        defined = set(re.findall(r'(--[a-z0-9-]+)\s*:', CSS))
        used = set(re.findall(r'var\((--[a-z0-9-]+)', CSS))
        self.assertEqual(sorted(used - defined - {'--i', '--d'}), [])        # --i/--d are set inline by templates

    def test_braces_are_balanced_and_dark_surfaces_are_dark(self):
        self.assertEqual(CSS.count('{'), CSS.count('}'))
        self.assertRegex(CSS, r'--bg:#0[0-9a-f]{5}')
        self.assertIn('color-scheme:dark', CSS)

    def test_main_surfaces_use_dark_tokens_not_light_colours(self):
        light = re.compile(r'background(?:-color)?\s*:\s*(?:#f[0-9a-f]{2,5}\b|white\b)', re.I)
        for selector in ('body', '.card', '.site-nav', '.auth-card', '.cmp-panel', '.form-control,.form-select',
                         '.table', '.strip-item', '.face-card', '.disclaimer', '.alert', '#dropZone', '.chip'):
            m = re.search(r'(?m)^' + re.escape(selector) + r'\{([^}]*)\}', CSS) or re.search(re.escape(selector) + r'\{([^}]*)\}', CSS)
            self.assertIsNotNone(m, selector)
            self.assertIsNone(light.search(m.group(1)), f'{selector} has a light background')

    def test_reduced_motion_is_still_respected(self):
        self.assertIn('prefers-reduced-motion:reduce', CSS)
