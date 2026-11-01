"""Login convenience (case-insensitive when unambiguous) and the command-line recovery tools."""
import io
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client

from accounts import mongo_auth as ma
from tests.base import MongoTestCase


def _try(username, password):
    return Client().post('/login/', {'username': username, 'password': password}).status_code == 302


class CaseInsensitiveLoginTests(MongoTestCase):
    def test_username_capitalisation_does_not_matter_when_unambiguous(self):
        ma.create_user('Manu', 'password123', role='operator')
        self.assertTrue(_try('Manu', 'password123'))
        self.assertTrue(_try('manu', 'password123'))
        self.assertTrue(_try('  MANU  ', 'password123'))
        self.assertFalse(_try('manu', 'wrong-password'))

    def test_exact_match_wins_when_two_legacy_names_differ_only_by_case(self):
        self.db.users.insert_many([
            {'user_id': 'U1', 'username': 'Sam', 'role': 'operator', 'is_active': True, 'password_hash': ma.hash_password('pass-for-Sam')},
            {'user_id': 'U2', 'username': 'sam', 'role': 'operator', 'is_active': True, 'password_hash': ma.hash_password('pass-for-sam')}])
        self.assertTrue(_try('Sam', 'pass-for-Sam'))
        self.assertTrue(_try('sam', 'pass-for-sam'))
        self.assertFalse(_try('SAM', 'pass-for-Sam'))        # ambiguous: no guessing which account was meant
        self.assertFalse(_try('SAM', 'pass-for-sam'))

    def test_deactivated_account_still_cannot_sign_in(self):
        ma.create_user('Manu', 'password123', role='operator')
        ma.set_user_active(self.db.users.find_one({'username': 'Manu'})['user_id'], False)
        self.assertFalse(_try('manu', 'password123'))

    def test_unknown_and_blank_usernames(self):
        self.assertFalse(_try('nobody', 'password123'))
        self.assertFalse(_try('', 'password123'))


class ResetPasswordCommandTests(MongoTestCase):
    def _run(self, *args):
        out = io.StringIO()
        call_command('reset_password', *args, stdout=out)
        return out.getvalue()

    def test_sets_a_new_password(self):
        self.assertIn('was changed', self._run('--username', 'admin_t', '--password', 'brand-new-pw'))
        self.assertTrue(_try('admin_t', 'brand-new-pw'))
        self.assertFalse(_try('admin_t', 'password123'))

    def test_username_is_case_insensitive_and_prompts_when_no_password_given(self):
        with mock.patch('getpass.getpass', side_effect=['typed-in-pw1', 'typed-in-pw1']):
            self._run('--username', 'ADMIN_T')
        self.assertTrue(_try('admin_t', 'typed-in-pw1'))

    def test_mismatched_confirmation_changes_nothing(self):
        with mock.patch('getpass.getpass', side_effect=['first-pass-1', 'second-pass-2']):
            with self.assertRaises(CommandError):
                self._run('--username', 'admin_t')
        self.assertTrue(_try('admin_t', 'password123'))

    def test_rejects_short_password_and_unknown_user(self):
        with self.assertRaises(CommandError):
            self._run('--username', 'admin_t', '--password', 'short')
        with self.assertRaises(CommandError) as cm:
            self._run('--username', 'ghost', '--password', 'long-enough-1')
        self.assertIn('list_users', str(cm.exception))
        self.assertTrue(_try('admin_t', 'password123'))

    def test_activate_flag_reenables_a_deactivated_account(self):
        uid = self.db.users.find_one({'username': 'op_t'})['user_id']
        ma.set_user_active(uid, False)
        self.assertFalse(_try('op_t', 'password123'))
        self._run('--username', 'op_t', '--password', 'another-pw-1', '--activate')
        self.assertTrue(_try('op_t', 'another-pw-1'))

    def test_legacy_account_without_user_id_can_be_recovered(self):
        self.db.users.insert_one({'username': 'old_one', 'role': 'operator', 'is_active': True,
                                  'password_hash': ma.hash_password('forgotten-pw')})
        self._run('--username', 'old_one', '--password', 'recovered-pw-1')
        self.assertTrue(_try('old_one', 'recovered-pw-1'))


class ListUsersCommandTests(MongoTestCase):
    def test_lists_accounts_without_secrets(self):
        out = io.StringIO()
        call_command('list_users', stdout=out)
        text = out.getvalue()
        for needle in ('admin_t', 'op_t', 'admin', 'operator', 'active', 'USERNAME'):
            self.assertIn(needle, text)
        self.assertNotIn('password', text.lower().replace('last sign-in', ''))
        self.assertNotIn(self.db.users.find_one({'username': 'admin_t'})['password_hash'][:20], text)

    def test_empty_database_hint(self):
        self.db.users.delete_many({})
        out = io.StringIO()
        call_command('list_users', stdout=out)
        self.assertIn('create_admin', out.getvalue())
