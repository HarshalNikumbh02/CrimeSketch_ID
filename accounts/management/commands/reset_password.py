"""
reset_password - set a new password for an account (e.g. a forgotten admin password).
Usage:  python manage.py reset_password --username Shravan        (prompts for the new password)
Add --activate to also re-enable a deactivated account.
"""
import getpass

from django.core.management.base import BaseCommand, CommandError

from accounts import mongo_auth
from core import database


class Command(BaseCommand):
    help = 'Set a new password for an existing account (and optionally re-activate it).'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True)
        parser.add_argument('--password', default=None, help='Avoid: it stays in your shell history. Omit to be prompted.')
        parser.add_argument('--activate', action='store_true', help='Also re-activate the account.')

    def handle(self, *args, **opts):
        if not database.ping_database():
            raise CommandError('Unable to connect to MongoDB. Please verify that MongoDB is running and MONGODB_URI is configured correctly.')
        user = mongo_auth.find_user_by_username(opts['username'])
        if not user:
            raise CommandError(f"No account named '{opts['username']}'. Run: python manage.py list_users")
        if not user.get('user_id'):                      # account from an older version
            mongo_auth.list_users()
            user = mongo_auth.find_user_by_username(user['username'])
        password = opts['password']
        if not password:
            password = getpass.getpass(f"New password for {user['username']} (min {mongo_auth.MIN_PASSWORD} chars): ")
            if password != getpass.getpass('Repeat the password: '):
                raise CommandError('The passwords do not match. Nothing was changed.')
        try:
            mongo_auth.set_user_password(user['user_id'], password)
            if opts['activate'] and user.get('is_active', True) is False:
                mongo_auth.set_user_active(user['user_id'], True)
                self.stdout.write(self.style.SUCCESS(f"Account '{user['username']}' re-activated."))
        except ValueError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(f"Password for '{user['username']}' was changed. You can sign in now."))
