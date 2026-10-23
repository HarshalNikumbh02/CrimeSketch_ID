"""download_models - fetch pretrained models into models/: SFace (embeddings), YuNet and YOLOv8-face (detection)."""
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand

ZOO = 'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/'
MODELS = {
    'face_recognition_sface_2021dec.onnx': [ZOO + 'face_recognition_sface/face_recognition_sface_2021dec.onnx'],
    'face_detection_yunet_2023mar.onnx': [ZOO + 'face_detection_yunet/face_detection_yunet_2023mar.onnx'],
    'yolov8n-face.pt': [
        'https://github.com/akanametov/yolo-face/releases/download/1.0.0/yolov8n-face.pt',
    ],
}


class Command(BaseCommand):
    help = 'Download pretrained SFace (embedding), YuNet and YOLOv8-face (detection) models.'

    def handle(self, *args, **opts):
        target = Path(__file__).resolve().parents[3] / 'models'
        target.mkdir(exist_ok=True)
        for name, urls in MODELS.items():
            dest = target / name
            if dest.exists() and dest.stat().st_size > 100_000:
                self.stdout.write(f'{name}: already present')
                continue
            ok = False
            for url in urls:
                self.stdout.write(f'Downloading {name} ...')
                try:
                    urllib.request.urlretrieve(url, dest)
                    if dest.stat().st_size < 100_000:
                        dest.unlink()
                        raise RuntimeError('downloaded file is too small (not a model)')
                    self.stdout.write(self.style.SUCCESS(f'  saved {dest} ({dest.stat().st_size // 1024} KB)'))
                    ok = True
                    break
                except Exception as exc:
                    self.stderr.write(self.style.WARNING(f'  failed: {exc}'))
            if not ok:
                self.stderr.write(self.style.ERROR(
                    f'  Could not fetch {name}. Download it manually into {target}\n'
                    f'  (YOLO weights: https://github.com/akanametov/yolo-face/releases/tag/1.0.0 -> yolov8n-face.pt; '
                    f'SFace/YuNet: https://github.com/opencv/opencv_zoo/tree/main/models)'))
