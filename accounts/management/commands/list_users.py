"""list_users - show every account (username, role, status). Never prints passwords."""
from django.core.management.base import BaseCommand, CommandError

from accounts import mongo_auth
from core import database


class Command(BaseCommand):
    help = 'List all user accounts in the current database.'

    def handle(self, *args, **opts):
        if not database.ping_database():
            raise CommandError('Unable to connect to MongoDB. Please verify that MongoDB is running and MONGODB_URI is configured correctly.')
        users = mongo_auth.list_users()
        self.stdout.write(f"Database: {self.style.SUCCESS(__import__('django.conf', fromlist=['settings']).settings.MONGODB_NAME)}")
        if not users:
            self.stdout.write('No accounts yet. Create the first admin with: python manage.py create_admin')
            return
        self.stdout.write(f"{'USERNAME':<24}{'ROLE':<10}{'STATUS':<13}LAST SIGN-IN")
        for u in users:
            status = 'active' if u.get('is_active', True) else 'deactivated'
            last = u['last_login'].strftime('%Y-%m-%d %H:%M') if u.get('last_login') else 'never'
            self.stdout.write(f"{u['username']:<24}{u.get('role', ''):<10}{status:<13}{last}")
