"""
seed_demo_data - import consented / licensed demo images as labelled demo candidates.

Place images in  demo_images/  (jpg/jpeg/png/webp, one clear face each) and run:
    python manage.py seed_demo_data

Candidates are named "Demo Person 01", "Demo Person 02", ... Embeddings are extracted from
the real images by the configured model. No images or embeddings are ever fabricated; if the
folder is empty the command only explains what to do.
"""
import os
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from core.database import get_collection, ping_database, ensure_indexes
from core.embeddings.face_encoder import extract_embedding_with_model, EmbeddingModelUnavailable
from core.matching.similarity_engine import embedding_to_list
from core.preprocessing.image_preprocessor import preprocess_image_for_search
from core.utils.helpers import generate_id, get_timestamp, save_face_image

EXTS = {'.jpg', '.jpeg', '.png', '.webp'}
DEMO_NOTE = 'Demo data (consented/licensed image).'


class Command(BaseCommand):
    help = 'Import images from demo_images/ as labelled demo candidates.'

    def add_arguments(self, parser):
        parser.add_argument('--dir', default=str(Path(settings.BASE_DIR) / 'demo_images'))
        parser.add_argument('--owner', default=None, help='Username whose workspace receives the demo candidates (default: the admin).')
        parser.add_argument('--clear', action='store_true', help='Remove previously seeded demo candidates first.')

    def handle(self, *args, **opts):
        if not ping_database():
            self.stderr.write(self.style.ERROR(
                'Unable to connect to MongoDB. Please verify that MongoDB is running and MONGODB_URI is configured correctly.'))
            return
        ensure_indexes()
        from accounts import mongo_auth
        owner = mongo_auth.find_user_by_username(opts['owner']) if opts['owner'] else next(
            (u for u in mongo_auth.list_users() if u.get('role') == 'admin'), None)
        if not owner:
            self.stderr.write(self.style.ERROR('No owner account found. Create the admin first (create_admin) or pass --owner USERNAME.'))
            return
        owner_id = owner['user_id']
        folder = Path(opts['dir'])
        images = sorted(p for p in folder.glob('*') if p.suffix.lower() in EXTS) if folder.is_dir() else []
        if not images:
            self.stdout.write(self.style.WARNING(
                f'No images found in {folder}.\n'
                'Add demo/consented/appropriately licensed face images there (one clear face per image) '
                'or add candidates through the web UI, then re-run this command.'))
            return

        col = get_collection('candidates')
        if opts['clear']:
            self.stdout.write(f"Removed {col.delete_many({'notes': DEMO_NOTE}).deleted_count} demo candidates.")

        existing = col.count_documents({'notes': DEMO_NOTE})
        created = 0
        for img_path in images:
            n = existing + created + 1
            name = f'Demo Person {n:02d}'
            res = preprocess_image_for_search(str(img_path), max_faces=1)
            if not res['success']:
                self.stdout.write(self.style.WARNING(f'  Skipped {img_path.name}: {res["error"]}'))
                continue
            face = res['faces'][0]
            try:
                emb, model = extract_embedding_with_model(face['face_bgr'])
            except EmbeddingModelUnavailable as exc:
                self.stderr.write(self.style.ERROR(str(exc)))
                return
            rel = f'candidates/{owner_id}/demo_{generate_id()}{img_path.suffix.lower()}'
            os.makedirs(os.path.dirname(os.path.join(settings.MEDIA_ROOT, rel)), exist_ok=True)
            shutil.copyfile(img_path, os.path.join(settings.MEDIA_ROOT, rel))
            face_path = save_face_image(face['face_bgr'], subfolder=f'candidates/{owner_id}', prefix='cand')
            col.insert_one({
                'owner_id': owner_id,
                'candidate_id': generate_id('CAND'), 'name': name, 'age': '', 'gender': '',
                'description': f'Demo reference person imported from {img_path.name}.',
                'notes': DEMO_NOTE, 'reference_image': rel, 'reference_image_path': rel,
                'face_image_path': face_path, 'embedding': embedding_to_list(emb),
                'embedding_model': model, 'status': 'active',
                'created_at': get_timestamp(), 'updated_at': get_timestamp(),
            })
            created += 1
            self.stdout.write(self.style.SUCCESS(f'  Created {name} from {img_path.name} (model={model})'))
        self.stdout.write(self.style.SUCCESS(f'Done. {created} demo candidate(s) created.'))
