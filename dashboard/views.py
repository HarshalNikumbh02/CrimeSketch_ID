"""
CrimeSketch-ID - Dashboard Views
"""
import logging
from datetime import datetime, timedelta
from django.shortcuts import render, redirect
from accounts.decorators import login_required
from core.database import get_collection, ping_database
from core.embeddings.face_encoder import get_encoder_info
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


def landing_view(request):
    """Public landing page shown before sign-in."""
    return render(request, 'landing.html', {'steps': LANDING_STEPS})


@login_required
def dashboard_view(request):
    try:
        if not ping_database():
            return render(request, 'dashboard/error.html', {
                'error': 'MongoDB is not reachable. Please ensure MongoDB is running.'
            })

        search_col = get_collection('search_history')
        candidates_col = get_collection('candidates')

        total_candidates = candidates_col.count_documents({'status': 'active'})
        total_searches = search_col.count_documents({})
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        today_searches = search_col.count_documents({'created_at': {'$gte': today}})

        # Average processing time
        pt_pipeline = [
            {'$match': {'processing_time': {'$exists': True, '$ne': None}}},
            {'$group': {'_id': None, 'avg': {'$avg': '$processing_time'}}}
        ]
        pt_result = list(search_col.aggregate(pt_pipeline))
        avg_pt = round(pt_result[0]['avg'], 2) if pt_result and pt_result[0].get('avg') is not None else None

        # Recent searches
        recent_searches = list(search_col.find().sort('created_at', -1).limit(5))
        for s in recent_searches:
            s['_id'] = str(s['_id'])
            pt = s.get('processing_time')
            s['pt_display'] = f"{pt:.2f}s" if pt and pt >= 1 else (f"{int(pt*1000)}ms" if pt else '—')

        # Search type distribution for mini chart
        type_pipeline = [
            {'$group': {'_id': '$search_type', 'count': {'$sum': 1}}}
        ]
        type_dist = {doc['_id']: doc['count'] for doc in search_col.aggregate(type_pipeline)}

        top_matches = []
        for item in get_collection('search_results').aggregate([
                {'$match': {'rank': 1}}, {'$group': {'_id': '$candidate_id', 'count': {'$sum': 1}}},
                {'$sort': {'count': -1}}, {'$limit': 5}]):
            cand = candidates_col.find_one({'candidate_id': item['_id']}, {'name': 1})
            top_matches.append({'name': cand['name'] if cand else 'Unknown', 'count': item['count']})

        encoder_info = get_encoder_info()

        return render(request, 'dashboard/dashboard.html', {
            'total_candidates': total_candidates,
            'total_searches': total_searches,
            'today_searches': today_searches,
            'avg_processing_time': avg_pt,
            'recent_searches': recent_searches,
            'type_dist': type_dist,
            'encoder_info': encoder_info,
            'detector': detector_name(),
            'top_matches': top_matches,
        })

    except Exception as e:
        logger.error(f"Dashboard error: {e}", exc_info=True)
        return render(request, 'dashboard/error.html', {'error': 'The dashboard could not be loaded. Check that MongoDB is running.'})
