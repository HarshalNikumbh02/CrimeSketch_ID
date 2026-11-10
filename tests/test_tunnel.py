"""Sharing through an HTTPS tunnel: authenticated media, CSRF behind a proxy, env-driven settings."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

from django.conf import settings
from django.test import Client, override_settings

from tests.base import MongoTestCase

MEDIA = tempfile.mkdtemp()
HOST = 'rivers-catalog-pending.trycloudflare.com'


@override_settings(MEDIA_ROOT=MEDIA)
class ProtectedMediaTests(MongoTestCase):
    """Files live under <kind>/<owner_id>/...; a client may open only their own folder."""

    def setUp(self):
        super().setUp()
        self.mine = f'candidates/{self.op_id}/face.jpg'
        self.theirs = f'candidates/{self.admin_id}/face.jpg'
        for rel in (self.mine, self.theirs, 'candidates/legacy_face.jpg'):
            os.makedirs(os.path.dirname(os.path.join(MEDIA, rel)), exist_ok=True)
            with open(os.path.join(MEDIA, rel), 'wb') as f:
                f.write(b'\xff\xd8\xff fake-jpeg-bytes')
        with open(os.path.join(os.path.dirname(MEDIA), 'secret_outside_media.txt'), 'w') as f:
            f.write('top secret')

    def test_anonymous_cannot_read_uploaded_images(self):
        r = Client().get('/media/' + self.mine)
        self.assertEqual(r.status_code, 401)
        self.assertNotIn(b'fake-jpeg', r.content)

    def test_client_can_read_own_files_only(self):
        c = self.login('op_t')
        r = c.get('/media/' + self.mine)
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'fake-jpeg-bytes', b''.join(r.streaming_content))
        self.assertEqual(c.get('/media/' + self.theirs).status_code, 403)             # another workspace
        self.assertEqual(c.get('/media/candidates/legacy_face.jpg').status_code, 403)  # files with no owner folder

    def test_admin_can_read_any_workspace_and_legacy_files(self):
        c = self.login('admin_t')
        for rel in (self.mine, self.theirs, 'candidates/legacy_face.jpg'):
            self.assertEqual(c.get('/media/' + rel).status_code, 200, rel)

    def test_missing_file_is_404_for_the_owner(self):
        self.assertEqual(self.login('op_t').get(f'/media/candidates/{self.op_id}/nope.jpg').status_code, 404)

    def test_path_traversal_is_blocked(self):
        c = self.login('op_t')
        for p in [f'/media/candidates/{self.op_id}/../{self.admin_id}/face.jpg',         # sneak into another folder
                  f'/media/candidates/{self.op_id}/%2e%2e/{self.admin_id}/face.jpg',
                  '/media/../secret_outside_media.txt', '/media/..%2fsecret_outside_media.txt',
                  f'/media/candidates/{self.op_id}/../../secret_outside_media.txt',
                  f'/media//candidates/{self.op_id}/face.jpg']:
            r = c.get(p)
            self.assertNotEqual(r.status_code, 200, p)
            if r.streaming:
                self.assertNotIn(b'top secret', b''.join(r.streaming_content))

    def test_works_with_debug_off(self):
        with override_settings(DEBUG=False):
            self.assertEqual(self.login('op_t').get('/media/' + self.mine).status_code, 200)


class TunnelCsrfTests(MongoTestCase):
    """The browser talks HTTPS to the tunnel; Django receives plain HTTP plus X-Forwarded-Proto."""

    def _login_via_tunnel(self):
        c = Client(enforce_csrf_checks=True)
        hdr = dict(HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO='https')
        page = c.get('/login/', **hdr)
        self.assertEqual(page.status_code, 200)
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode()).group(1)
        return c.post('/login/', {'username': 'op_t', 'password': 'password123', 'csrfmiddlewaretoken': token},
                      HTTP_ORIGIN='https://' + HOST, **hdr)

    @override_settings(ALLOWED_HOSTS=['.trycloudflare.com'], CSRF_TRUSTED_ORIGINS=['https://*.trycloudflare.com'])
    def test_login_works_with_trusted_origin_wildcard(self):
        r = self._login_via_tunnel()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/dashboard/')

    @override_settings(ALLOWED_HOSTS=['.trycloudflare.com'], CSRF_TRUSTED_ORIGINS=[],
                       SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO', 'https'))
    def test_login_works_with_proxy_header_alone(self):
        self.assertEqual(self._login_via_tunnel().status_code, 302)

    @override_settings(ALLOWED_HOSTS=['.trycloudflare.com'], CSRF_TRUSTED_ORIGINS=[])
    def test_control_without_either_setting_login_is_rejected(self):
        self.assertEqual(self._login_via_tunnel().status_code, 403)       # proves the settings are what fix it

    @override_settings(ALLOWED_HOSTS=['localhost'])
    def test_unlisted_host_is_refused(self):
        self.assertEqual(Client().get('/login/', HTTP_HOST=HOST).status_code, 400)


class EnvSettingsTests(MongoTestCase):
    def _settings(self, **env):
        code = ("import config.settings as c; "
                "print(c.DEBUG, c.ALLOWED_HOSTS, c.CSRF_TRUSTED_ORIGINS, getattr(c, 'SECURE_PROXY_SSL_HEADER', None), c.MEDIA_ROOT, c.MONGODB_NAME)")
        full = dict(os.environ, SECRET_KEY='x', **env)
        return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=full,
                              cwd=str(settings.BASE_DIR)).stdout.strip()

    def test_demo_environment(self):
        out = self._settings(DEBUG='False', ALLOWED_HOSTS='localhost,.trycloudflare.com',
                             CSRF_TRUSTED_ORIGINS='https://*.trycloudflare.com', BEHIND_PROXY='True',
                             MEDIA_ROOT='/tmp/demo_media', MONGODB_NAME='crimesketch_demo')
        self.assertEqual(out, "False ['localhost', '.trycloudflare.com'] ['https://*.trycloudflare.com'] "
                              "('HTTP_X_FORWARDED_PROTO', 'https') /tmp/demo_media crimesketch_demo")

    def test_defaults_are_unchanged(self):
        env = {k: v for k, v in os.environ.items() if k not in ('BEHIND_PROXY', 'MEDIA_ROOT', 'CSRF_TRUSTED_ORIGINS', 'MONGODB_NAME', 'DEBUG', 'ALLOWED_HOSTS')}
        code = "import config.settings as c; print(c.CSRF_TRUSTED_ORIGINS, getattr(c, 'SECURE_PROXY_SSL_HEADER', None), c.MEDIA_ROOT.name)"
        out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=dict(env, SECRET_KEY='x'),
                             cwd=str(settings.BASE_DIR)).stdout.strip()
        self.assertEqual(out, "[] None media")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)
    try:
        os.remove(os.path.join(os.path.dirname(MEDIA), 'secret_outside_media.txt'))
    except OSError:
        pass


class ResetDemoTests(MongoTestCase):
    def _run(self, name, media_dir):
        import io
        from django.core.management import call_command
        client = __import__('mongomock').MongoClient()
        client[name]['users'].insert_one({'u': 1})
        out = io.StringIO()
        with override_settings(MONGODB_NAME=name, MEDIA_ROOT=media_dir), \
                mock.patch('core.management.commands.reset_demo.get_client', return_value=client):
            call_command('reset_demo', '--yes', stdout=out)
        return client, out.getvalue()

    def test_deletes_demo_database_and_media(self):
        media = os.path.join(tempfile.mkdtemp(), 'media_demo')
        os.makedirs(media)
        open(os.path.join(media, 'a.jpg'), 'w').close()
        client, out = self._run('crimesketch_demo', media)
        self.assertNotIn('crimesketch_demo', client.list_database_names())
        self.assertFalse(os.path.exists(media))
        self.assertIn('Dropped database', out)

    def test_refuses_normal_database_name(self):
        from django.core.management.base import CommandError
        media = os.path.join(tempfile.mkdtemp(), 'media_demo')
        os.makedirs(media)
        with self.assertRaises(CommandError):
            self._run('crimesketch_id', media)
        self.assertTrue(os.path.exists(media))                          # nothing deleted

    def test_refuses_normal_media_folder(self):
        from django.core.management.base import CommandError
        media = os.path.join(tempfile.mkdtemp(), 'media')
        os.makedirs(media)
        with self.assertRaises(CommandError):
            self._run('crimesketch_demo', media)
        self.assertTrue(os.path.exists(media))

    def test_bat_scripts_exist_and_use_demo_names(self):
        base = os.path.join(settings.BASE_DIR, 'scripts')
        env = open(os.path.join(base, 'demo_env.bat')).read()
        for needle in ['DEBUG=False', 'trycloudflare.com', 'BEHIND_PROXY=True', 'MONGODB_NAME=crimesketch_demo', 'media_demo']:
            self.assertIn(needle, env)
        server = open(os.path.join(base, 'demo_server.bat')).read()
        self.assertIn('127.0.0.1:8000', server)                         # not exposed to the LAN directly
        self.assertIn('cloudflared tunnel --url http://127.0.0.1:8000', open(os.path.join(base, 'demo_tunnel.bat')).read())
