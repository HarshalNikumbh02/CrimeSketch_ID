"""
Management command: create_admin
Usage: python manage.py create_admin --username admin --password secret --email admin@example.com
"""
from django.core.management.base import BaseCommand
from accounts.mongo_auth import create_user, get_user_by_username
from core.database import ping_database, ensure_indexes


class Command(BaseCommand):
    help = 'Create an admin user in MongoDB'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='admin')
        parser.add_argument('--password', default=None, help='If omitted you will be prompted.')
        parser.add_argument('--email', default='admin@crimesketch.local')
        parser.add_argument('--role', default='admin', choices=['admin', 'operator'])

    def handle(self, *args, **options):
        if not ping_database():
            self.stderr.write(self.style.ERROR('Cannot connect to MongoDB. Is it running?'))
            return

        ensure_indexes()
        if not options['password']:
            import getpass
            options['password'] = getpass.getpass('Password (min 8 chars): ')
        if len(options['password']) < 8:
            self.stderr.write(self.style.ERROR('Password must be at least 8 characters.'))
            return
        username = options['username']
        existing = get_user_by_username(username)
        if existing:
            self.stdout.write(self.style.WARNING(f"User '{username}' already exists."))
            return

        try:
            create_user(
                username=username,
                password=options['password'],
                email=options['email'],
                role=options['role'],
            )
            self.stdout.write(self.style.SUCCESS(
                f"User '{username}' ({options['role']}) created successfully."
            ))
        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Error: {e}"))
