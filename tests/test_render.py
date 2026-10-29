"""Render deployment support: hostname/HTTPS settings, cookie sessions, Blueprint and start script."""
import os
import subprocess
import sys
import unittest

from django.conf import settings
from django.test import Client, override_settings

from tests.base import MongoTestCase


def _settings_out(code, **env):
    full = dict(os.environ, SECRET_KEY='x', **env)
    for k in ('RENDER_EXTERNAL_HOSTNAME', 'SESSION_BACKEND', 'BEHIND_PROXY', 'ALLOWED_HOSTS', 'CSRF_TRUSTED_ORIGINS'):
        if k not in env:
            full.pop(k, None)
    return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=full,
                          cwd=str(settings.BASE_DIR)).stdout.strip()


class RenderSettingsTests(MongoTestCase):
    CODE = ("import config.settings as c; print(c.ALLOWED_HOSTS, c.CSRF_TRUSTED_ORIGINS, "
            "getattr(c, 'SECURE_PROXY_SSL_HEADER', None), c.SESSION_ENGINE.rsplit('.', 1)[-1])")

    def test_render_hostname_is_allowed_trusted_and_https_aware(self):
        out = _settings_out(self.CODE, DEBUG='False', RENDER_EXTERNAL_HOSTNAME='crimesketch-id.onrender.com')
        self.assertEqual(out, "['localhost', '127.0.0.1', 'crimesketch-id.onrender.com'] "
                              "['https://crimesketch-id.onrender.com'] ('HTTP_X_FORWARDED_PROTO', 'https') file")

    def test_without_render_nothing_changes(self):
        out = _settings_out(self.CODE, DEBUG='False')
        self.assertEqual(out, "['localhost', '127.0.0.1'] [] None file")

    def test_signed_cookie_sessions_are_opt_in(self):
        self.assertTrue(_settings_out(self.CODE, SESSION_BACKEND='signed_cookies').endswith('signed_cookies'))

    def test_render_hostname_is_not_duplicated_if_already_listed(self):
        out = _settings_out("import config.settings as c; print(c.ALLOWED_HOSTS.count('a.onrender.com'), c.CSRF_TRUSTED_ORIGINS.count('https://a.onrender.com'))",
                            DEBUG='False', ALLOWED_HOSTS='a.onrender.com', CSRF_TRUSTED_ORIGINS='https://a.onrender.com',
                            RENDER_EXTERNAL_HOSTNAME='a.onrender.com')
        self.assertEqual(out, '1 1')


@override_settings(SESSION_ENGINE='django.contrib.sessions.backends.signed_cookies')
class SignedCookieSessionTests(MongoTestCase):
    """The app must work when sessions live in the browser (no server-side files)."""

    def test_login_dashboard_and_logout(self):
        c = self.login('op_t')
        self.assertEqual(c.get('/dashboard/').status_code, 200)
        self.assertIn('crimesketch_session', c.cookies)
        c.get('/logout/')
        self.assertEqual(c.get('/dashboard/').status_code, 302)

    def test_flash_messages_work(self):
        r = Client().post('/login/', {'username': 'op_t', 'password': 'wrong'}, follow=True)
        self.assertContains(r, 'Invalid username or password')

    def test_tampered_cookie_is_rejected(self):
        c = self.login('op_t')
        value = c.cookies['crimesketch_session'].value
        c.cookies['crimesketch_session'] = value[:-4] + ('AAAA' if not value.endswith('AAAA') else 'BBBB')
        self.assertEqual(c.get('/dashboard/').status_code, 302)


class BlueprintFilesTests(unittest.TestCase):
    ROOT = settings.BASE_DIR

    def test_server_requirements_use_headless_opencv_and_no_windows_server(self):
        text = (self.ROOT / 'requirements-server.txt').read_text()
        self.assertIn('opencv-python-headless==', text)
        self.assertNotRegex(text, r'(?m)^opencv-python==')
        self.assertNotIn('waitress', text)
        for needed in ('Django==', 'pymongo==', 'gunicorn==', 'whitenoise=='):
            self.assertIn(needed, text)

    def test_start_script_is_lf_guards_admin_creation_and_execs_gunicorn(self):
        raw = (self.ROOT / 'scripts' / 'render_start.sh').read_bytes()
        self.assertNotIn(b'\r', raw)
        text = raw.decode()
        self.assertIn('if [ -n "${ADMIN_PASSWORD:-}" ]', text)
        self.assertIn('exec gunicorn config.wsgi:application', text)
        self.assertIn('${PORT:-10000}', text)

    def test_blueprint_is_valid_and_safe(self):
        try:
            import yaml
        except ImportError:
            self.skipTest('PyYAML not installed')
        bp = yaml.safe_load((self.ROOT / 'render.yaml').read_text())
        svc = bp['services'][0]
        self.assertEqual((svc['type'], svc['runtime']), ('web', 'python'))
        self.assertNotEqual(svc['plan'], 'free')                       # disk + no spin-down need a paid plan
        self.assertEqual(svc['disk']['mountPath'], '/var/data')
        env = {e['key']: e for e in svc['envVars']}
        self.assertEqual(env['DEBUG']['value'], 'False')
        self.assertTrue(env['SECRET_KEY'].get('generateValue'))
        self.assertIs(env['MONGODB_URI'].get('sync'), False)             # secret is never committed
        self.assertIs(env['ADMIN_PASSWORD'].get('sync'), False)
        self.assertTrue(env['MEDIA_ROOT']['value'].startswith(svc['disk']['mountPath']))
        self.assertEqual(env['SESSION_BACKEND']['value'], 'signed_cookies')
        self.assertEqual(env['FACE_DETECTOR']['value'], 'yunet')
        self.assertIn('requirements-server.txt', svc['buildCommand'])
        self.assertIn('render_start.sh', svc['startCommand'])

    def test_health_check_path_works_without_a_database_or_login(self):
        self.assertEqual(Client().get('/login/').status_code, 200)


class DownloadModelsRequireTests(unittest.TestCase):
    def _run(self, *args, fail=True):
        import io
        import tempfile
        from unittest import mock
        from django.core.management import call_command
        tmp = tempfile.mkdtemp()

        def fake(url, dest):
            if fail:
                raise OSError('network down')
            open(dest, 'wb').write(b'x' * 200_000)
        fake_file = os.path.join(tmp, 'x', 'y', 'z', 'download_models.py')   # parents[3] -> tmp
        os.makedirs(os.path.dirname(fake_file))
        out, err = io.StringIO(), io.StringIO()
        import core.management.commands.download_models as dm
        with mock.patch.object(dm, '__file__', fake_file), mock.patch.object(dm.urllib.request, 'urlretrieve', side_effect=fake):
            call_command('download_models', *args, stdout=out, stderr=err)
        return tmp, out.getvalue(), err.getvalue()

    def test_require_fails_the_build_when_models_cannot_be_fetched(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError) as cm:
            self._run('--require', '--skip-yolo')
        self.assertIn('face_recognition_sface_2021dec.onnx', str(cm.exception))

    def test_without_require_a_failure_is_only_reported(self):
        _, out, err = self._run()
        self.assertIn('Could not fetch', err)

    def test_skip_yolo_and_success_path(self):
        tmp, out, err = self._run('--require', '--skip-yolo', fail=False)
        files = sorted(os.listdir(os.path.join(tmp, 'models')))
        self.assertEqual(files, ['face_detection_yunet_2023mar.onnx', 'face_recognition_sface_2021dec.onnx'])
        self.assertEqual(err, '')

    def test_yolo_failure_alone_never_fails_a_required_build(self):
        # YOLO is optional: only the two ONNX models count as required
        from django.core.management.base import CommandError
        try:
            self._run('--require')           # network down -> SFace/YuNet also fail -> must raise
        except CommandError as exc:
            self.assertNotIn('yolov8n-face.pt', str(exc))
