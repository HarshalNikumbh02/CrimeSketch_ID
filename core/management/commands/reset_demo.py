"""reset_demo - delete a DEMO database and its media folder after a client trial.

Safety guard: refuses unless BOTH the MongoDB database name and the media folder name contain "demo",
so it can never wipe your normal data. scripts\\demo_env.bat sets those names.
"""
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.database import get_client


class Command(BaseCommand):
    help = 'Delete the demo MongoDB database and the demo media folder (names must contain "demo").'

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='Do not ask for confirmation.')

    def handle(self, *args, **opts):
        name, media = settings.MONGODB_NAME, Path(settings.MEDIA_ROOT)
        if 'demo' not in name.lower() or 'demo' not in media.name.lower():
            raise CommandError(
                f"Refusing to delete: database '{name}' and media folder '{media.name}' must BOTH contain 'demo'. "
                "Run this through scripts\\demo_cleanup.bat (or set MONGODB_NAME / MEDIA_ROOT to demo names).")
        if not opts['yes']:
            self.stdout.write(f"This will permanently delete database '{name}' and folder '{media}'.")
            if input("Type YES to continue: ").strip() != 'YES':
                self.stdout.write('Cancelled.')
                return
        get_client().drop_database(name)
        self.stdout.write(self.style.SUCCESS(f"Dropped database '{name}'."))
        if media.exists():
            shutil.rmtree(media)
            self.stdout.write(self.style.SUCCESS(f"Deleted folder '{media}'."))
