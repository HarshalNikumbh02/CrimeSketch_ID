"""download_models - fetch the pretrained OpenCV Zoo models (SFace + YuNet) into models/."""
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand

BASE = 'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/'
MODELS = {
    'face_recognition_sface_2021dec.onnx': BASE + 'face_recognition_sface/face_recognition_sface_2021dec.onnx',
    'face_detection_yunet_2023mar.onnx': BASE + 'face_detection_yunet/face_detection_yunet_2023mar.onnx',
}


class Command(BaseCommand):
    help = 'Download pretrained SFace (embedding) and YuNet (detection) ONNX models.'

    def handle(self, *args, **opts):
        target = Path(__file__).resolve().parents[3] / 'models'
        target.mkdir(exist_ok=True)
        for name, url in MODELS.items():
            dest = target / name
            if dest.exists() and dest.stat().st_size > 100_000:
                self.stdout.write(f'{name}: already present')
                continue
            self.stdout.write(f'Downloading {name} ...')
            try:
                urllib.request.urlretrieve(url, dest)
                if dest.stat().st_size < 100_000:
                    dest.unlink()
                    raise RuntimeError('downloaded file is too small (not a model)')
                self.stdout.write(self.style.SUCCESS(f'  saved {dest} ({dest.stat().st_size // 1024} KB)'))
            except Exception as exc:
                self.stderr.write(self.style.ERROR(
                    f'  failed: {exc}\n  Download manually from https://github.com/opencv/opencv_zoo '
                    f'(models/face_recognition_sface, models/face_detection_yunet) into {target}'))
