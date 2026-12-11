"""Themes: light by default, dark available through a toggle; the stylesheet stays self-consistent."""
import re
import unittest
from datetime import datetime

from django.conf import settings
from django.test import Client

from tests.base import MongoTestCase

CSS = (settings.BASE_DIR / 'static' / 'css' / 'main.css').read_text()
JS = (settings.BASE_DIR / 'static' / 'js' / 'ui.js').read_text()


class ThemeMarkupTests(MongoTestCase):
    def test_every_page_defaults_to_light_and_has_a_theme_toggle(self):
        c = self.login('admin_t')
        for url, client in (('/', Client()), ('/login/', Client()), ('/dashboard/', c), ('/search/sketch/', c),
                            ('/search/live/', c), ('/candidates/', c), ('/history/', c), ('/analytics/', c),
                            ('/evaluation/', c), ('/users/', c), ('/help/', c), ('/about/', c), ('/settings/', c)):
            html = client.get(url).content.decode()
            self.assertIn('data-bs-theme="light"', html, url)
            self.assertNotIn('data-bs-theme="dark"', html, url)
            self.assertIn('id="themeToggle"', html, url)
            self.assertIn("localStorage.getItem('cs-theme')", html, url)       # saved choice applied before first paint
            self.assertIn('content="#f6f7fb"', html, url)
            self.assertNotIn('content="#09090b"', html, url)

    def test_toggle_script_stores_the_choice(self):
        self.assertIn("setItem('cs-theme'", JS)
        self.assertIn('themeToggle', JS)

    def test_no_light_only_bootstrap_utilities_remain_in_templates(self):
        for path in (settings.BASE_DIR / 'templates').rglob('*.html'):
            text = path.read_text()
            for bad in ('bg-white', 'bg-light', 'text-dark', 'btn-light', 'border-light'):
                self.assertNotRegex(text, r'\b' + bad + r'\b', f'{path.name}: {bad}')

    def test_landing_header_has_no_hard_coded_colour(self):
        html = Client().get('/').content.decode()
        self.assertIn('stroke="currentColor"', html)
        self.assertNotIn('style="background:rgba(255,255,255', html)

    def test_chart_colours_follow_the_theme(self):
        self.db.search_history.insert_one({'search_id': 'S1', 'search_type': 'IMAGE', 'user': 'admin_t',
                                           'created_at': datetime.utcnow(), 'processing_time': 0.3, 'status': 'completed'})
        html = self.login('admin_t').get('/analytics/').content.decode()      # charts only render when there is data
        self.assertIn('Chart.defaults.color', html)
        self.assertIn("css('--muted')", html)
        self.assertNotIn('#8f8f9b', html)


class StylesheetTests(unittest.TestCase):
    def test_every_css_variable_used_is_defined(self):
        defined = set(re.findall(r'(--[a-z0-9-]+)\s*:', CSS))
        used = set(re.findall(r'var\((--[a-z0-9-]+)', CSS))
        self.assertEqual(sorted(used - defined - {'--i', '--d'}), [])        # --i/--d are set inline by templates

    def test_braces_are_balanced_and_both_themes_are_defined(self):
        self.assertEqual(CSS.count('{'), CSS.count('}'))
        self.assertIn(':root,[data-bs-theme=light]', CSS)
        self.assertIn('[data-bs-theme=dark]', CSS)
        self.assertRegex(CSS, r'color-scheme:light')
        self.assertRegex(CSS, r'color-scheme:dark')

    def test_both_themes_define_the_same_tokens(self):
        light = CSS.split(':root,[data-bs-theme=light]{')[1].split('}')[0]
        dark = CSS.split('[data-bs-theme=dark]{')[1].split('}')[0]
        names = lambda block: set(re.findall(r'(--[a-z0-9-]+)\s*:', block))
        shared = {'--radius', '--gutter', '--ease', '--font'}
        self.assertEqual(names(light) - shared, names(dark))

    def test_light_theme_uses_a_light_background_and_dark_theme_a_dark_one(self):
        light = CSS.split(':root,[data-bs-theme=light]{')[1].split('}')[0]
        dark = CSS.split('[data-bs-theme=dark]{')[1].split('}')[0]
        self.assertRegex(light, r'--bg:#f[0-9a-f]{5}')
        self.assertRegex(dark, r'--bg:#0[0-9a-f]{5}')

    def test_main_surfaces_use_tokens_not_fixed_colours(self):
        fixed = re.compile(r'background(?:-color)?\s*:\s*(?:#[0-9a-f]{3,6}\b|white\b|black\b)', re.I)
        for selector in ('body', '.card', '.site-nav', '.auth-card', '.cmp-panel', '.form-control,.form-select',
                         '.table', '.strip-item', '.face-card', '.disclaimer', '.alert', '#dropZone', '.chip'):
            m = re.search(r'(?m)^' + re.escape(selector) + r'\{([^}]*)\}', CSS) or re.search(re.escape(selector) + r'\{([^}]*)\}', CSS)
            self.assertIsNotNone(m, selector)
            self.assertIsNone(fixed.search(m.group(1)), f'{selector} has a fixed background colour')

    def test_reduced_motion_is_still_respected(self):
        self.assertIn('prefers-reduced-motion:reduce', CSS)


class ButtonContrastTests(unittest.TestCase):
    """Regression: the primary button once had dark text on a dark fill in the light theme."""
    def test_primary_button_text_uses_a_token_that_contrasts_with_its_fill(self):
        self.assertIn('.btn-navy,.btn-primary{background:var(--btn-bg);color:var(--btn-ink)', CSS)
        light = CSS.split(':root,[data-bs-theme=light]{')[1].split('}')[0]
        dark = CSS.split('[data-bs-theme=dark]{')[1].split('}')[0]
        self.assertRegex(light, r'--btn-bg:#0f172a;\s*--btn-ink:#ffffff')
        self.assertRegex(dark, r'--btn-bg:#f4f4f5;\s*--btn-ink:#09090b')
        self.assertRegex(light, r'--btn-hi-bg:#2f5bff;\s*--btn-hi-ink:#ffffff')
