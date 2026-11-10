"""CrimeSketch-ID - Landing page and dashboard (all figures come from MongoDB)."""
import logging
from collections import Counter
from datetime import datetime, timedelta

from django.shortcuts import render, redirect

from accounts.decorators import login_required
from core import workspace
from core.database import get_collection, ping_database
from core.embeddings.face_encoder import get_encoder_info
from core.preprocessing import yolo_detector
from core.preprocessing.image_preprocessor import detector_name

logger = logging.getLogger(__name__)

LANDING_STEPS = [
    ('Upload or stream', 'A sketch, a photo, or live video from your camera.'),
    ('Preprocess', 'Decode, validate and normalise the image.'),
    ('Detect faces', 'Find up to ten faces per frame (YOLO when installed).'),
    ('Align & crop', 'Level each face using landmarks where available.'),
    ('Embed', 'A pretrained network turns each face into a vector.'),
    ('Rank', 'Cosine similarity against stored references, top-K shown.'),
]


def yolo_summary(detector):
    """(label, dot colour, hint) describing the YOLO state precisely."""
    st = yolo_detector.status()
    if detector == 'YOLOv8-face':
        return 'Active', 'ok', ''
    if st['failed']:
        return 'Failed to load', 'warn', (f'YOLO was found but could not run (see the terminal for the error). '
                                          f'The app is using {detector} instead.')
    if st['package'] and st['weights']:
        return 'Installed, not selected', 'off', 'Set FACE_DETECTOR=auto (or yolo) in .env and restart the server to use it.'
    steps = []
    if not st['package']:
        steps.append('pip install -r requirements-yolo.txt')
    if not st['weights']:
        steps.append('python manage.py download_models')
    label = 'Not installed' if not st['package'] and not st['weights'] else (
        'Package missing' if not st['package'] else 'Weights missing')
    return label, 'off', 'To enable YOLO run: ' + '  then  '.join(steps) + ' - then restart the server.'


def landing_view(request):
    """Public landing page shown before sign-in."""
    return render(request, 'landing.html', {'steps': LANDING_STEPS})


def _fmt_time(pt):
    if pt is None:
        return '—'
    return f"{pt:.2f}s" if pt >= 1 else f"{int(pt * 1000)}ms"


def activity_series(search_col, days=14, flt=None):
    """Searches per day for the last `days` days (zero-filled). Real data only."""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=days - 1)
    counts = Counter(d['created_at'].date() for d in
                     search_col.find({'$and': [flt, {'created_at': {'$gte': start}}]} if flt else {'created_at': {'$gte': start}},
                                     {'created_at': 1}) if d.get('created_at'))
    series = [{'label': (start + timedelta(days=i)).strftime('%d %b'),
               'count': counts.get((start + timedelta(days=i)).date(), 0)} for i in range(days)]
    peak = max((s['count'] for s in series), default=0)
    for s in series:
        s['pct'] = round(s['count'] / peak * 100) if peak else 0
    return series, sum(s['count'] for s in series)


def outcome_summary(faces_col, flt=None):
    """How analysed faces were classified: potential match / unknown face / not compared."""
    raw = Counter()
    for d in faces_col.aggregate(([{'$match': flt}] if flt else []) + [{'$group': {'_id': '$match_status', 'count': {'$sum': 1}}}]):
        raw[d['_id'] or 'unmatched'] += d['count']      # None (older records) and 'unmatched' are one bucket
    match, unknown = raw.get('match', 0), raw.get('unknown', 0)
    other = sum(v for k, v in raw.items() if k not in ('match', 'unknown'))
    total = match + unknown + other

    def pct(n):
        return round(n / total * 100, 1) if total else 0
    return {'total': total, 'match': match, 'unknown': unknown, 'other': other,
            'match_pct': pct(match), 'unknown_pct': pct(unknown), 'other_pct': pct(other)}


@login_required
def dashboard_view(request):
    try:
        if not ping_database():
            return render(request, 'dashboard/error.html', {
                'error': 'MongoDB is not reachable. Please ensure MongoDB is running.'})

        search_col = get_collection('search_history')
        candidates_col = get_collection('candidates')
        faces_col = get_collection('detected_faces')

        flt = workspace.owner_filter(request)                  # everything below is limited to this workspace
        total_candidates = candidates_col.count_documents(workspace.scope(request, {'status': 'active'}))
        refs_ready = candidates_col.count_documents(
            workspace.scope(request, {'status': 'active', 'embedding': {'$exists': True, '$ne': None}}))
        total_searches = search_col.count_documents(flt)
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        today_searches = search_col.count_documents(workspace.scope(request, {'created_at': {'$gte': today}}))

        pt = list(search_col.aggregate([
            {'$match': workspace.scope(request, {'processing_time': {'$exists': True, '$ne': None}})},
            {'$group': {'_id': None, 'avg': {'$avg': '$processing_time'}}}]))
        avg_pt = round(pt[0]['avg'], 2) if pt and pt[0].get('avg') is not None else None

        recent = list(search_col.find(flt).sort('created_at', -1).limit(6))
        for s in recent:
            s['pt_display'] = _fmt_time(s.get('processing_time'))
            face = faces_col.find_one({'search_id': s.get('search_id'), 'face_index': 0}, {'face_image': 1})
            s['thumb'] = (face or {}).get('face_image')

        type_dist = {d['_id']: d['count'] for d in
                     search_col.aggregate([{'$match': flt}, {'$group': {'_id': '$search_type', 'count': {'$sum': 1}}}])}

        top_matches = []
        for item in get_collection('search_results').aggregate([
                {'$match': workspace.scope(request, {'rank': 1})}, {'$group': {'_id': '$candidate_id', 'count': {'$sum': 1}}},
                {'$sort': {'count': -1}}, {'$limit': 5}]):
            cand = candidates_col.find_one({'candidate_id': item['_id']}, {'name': 1})
            top_matches.append({'name': cand['name'] if cand else 'Removed candidate', 'count': item['count']})

        activity, activity_total = activity_series(search_col, flt=flt)
        encoder = get_encoder_info()
        detector = detector_name()
        yolo_label, yolo_dot, yolo_hint = yolo_summary(detector)

        return render(request, 'dashboard/dashboard.html', {
            'total_candidates': total_candidates, 'refs_ready': refs_ready,
            'total_searches': total_searches, 'today_searches': today_searches,
            'avg_processing_time': avg_pt, 'recent_searches': recent, 'type_dist': type_dist,
            'top_matches': top_matches, 'activity': activity, 'activity_total': activity_total,
            'outcomes': outcome_summary(faces_col, flt), 'encoder_info': encoder,
            'detector': detector, 'yolo_active': detector == 'YOLOv8-face',
            'yolo_installed': yolo_detector.is_available(),
            'yolo_label': yolo_label, 'yolo_dot': yolo_dot, 'yolo_hint': yolo_hint,
        })
    except Exception:
        logger.error('Dashboard error', exc_info=True)
        return render(request, 'dashboard/error.html', {
            'error': 'The dashboard could not be loaded. Check that MongoDB is running.'})
