"""
CrimeSketch-ID - Analytics Views
Real analytics from MongoDB data only.
"""
import logging
from datetime import datetime, timedelta
from collections import defaultdict
from django.shortcuts import render
from accounts.decorators import login_required
from core import workspace
from core.database import get_collection

logger = logging.getLogger(__name__)


@login_required
def analytics_view(request):
    search_col = get_collection('search_history')
    candidates_col = get_collection('candidates')
    results_col = get_collection('search_results')

    # ── Search type distribution ───────────────────────────────────────────
    flt = workspace.owner_filter(request)                       # limited to the active workspace
    type_pipeline = [
        {'$match': flt},
        {'$group': {'_id': '$search_type', 'count': {'$sum': 1}}}
    ]
    type_dist = {doc['_id']: doc['count'] for doc in search_col.aggregate(type_pipeline)}

    # ── Searches per day (last 30 days) ───────────────────────────────────
    thirty_ago = datetime.utcnow() - timedelta(days=30)
    daily_pipeline = [
        {'$match': workspace.scope(request, {'created_at': {'$gte': thirty_ago}})},
        {'$group': {
            '_id': {
                'year': {'$year': '$created_at'},
                'month': {'$month': '$created_at'},
                'day': {'$dayOfMonth': '$created_at'},
            },
            'count': {'$sum': 1}
        }},
        {'$sort': {'_id': 1}},
    ]
    daily_raw = list(search_col.aggregate(daily_pipeline))
    daily_labels = []
    daily_values = []
    for doc in daily_raw:
        d = doc['_id']
        label = f"{d['year']}-{d['month']:02d}-{d['day']:02d}"
        daily_labels.append(label)
        daily_values.append(doc['count'])

    # ── Average processing time ────────────────────────────────────────────
    pt_pipeline = [
        {'$match': workspace.scope(request, {'processing_time': {'$exists': True, '$ne': None}})},
        {'$group': {'_id': None, 'avg': {'$avg': '$processing_time'}, 'total': {'$sum': 1}}}
    ]
    pt_result = list(search_col.aggregate(pt_pipeline))
    avg_pt = round(pt_result[0]['avg'], 3) if pt_result and pt_result[0].get('avg') is not None else None

    # ── Top matched candidates ─────────────────────────────────────────────
    top_cand_pipeline = [
        {'$match': flt},
        {'$group': {'_id': '$candidate_id', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}},
        {'$limit': 10},
    ]
    top_cands_raw = list(results_col.aggregate(top_cand_pipeline))
    top_candidates = []
    for item in top_cands_raw:
        cid = item['_id']
        cand = candidates_col.find_one({'candidate_id': cid}, {'name': 1, 'gender': 1})
        top_candidates.append({
            'candidate_id': cid,
            'name': cand.get('name', 'Unknown') if cand else 'Unknown',
            'match_count': item['count'],
        })

    # ── Summary stats ──────────────────────────────────────────────────────
    total_searches = search_col.count_documents(flt)
    total_candidates = candidates_col.count_documents(workspace.scope(request, {'status': 'active'}))
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_searches = search_col.count_documents(workspace.scope(request, {'created_at': {'$gte': today}}))

    # ── Similarity score distribution ──────────────────────────────────────
    score_pipeline = [
        {'$match': flt},
        {'$bucket': {
            'groupBy': '$similarity_score',
            'boundaries': [0, 20, 40, 60, 70, 80, 90, 100.01],
            'default': 'Other',
            'output': {'count': {'$sum': 1}}
        }}
    ]
    score_dist_raw = list(results_col.aggregate(score_pipeline))
    score_labels = ['0-20%', '20-40%', '40-60%', '60-70%', '70-80%', '80-90%', '90-100%']
    score_values = [0] * 7
    bucket_map = {0: 0, 20: 1, 40: 2, 60: 3, 70: 4, 80: 5, 90: 6}
    for doc in score_dist_raw:
        idx = bucket_map.get(doc.get('_id'), None)
        if idx is not None:
            score_values[idx] = doc['count']

    return render(request, 'analytics/dashboard.html', {
        'type_dist': type_dist,
        'daily_labels': daily_labels,
        'daily_values': daily_values,
        'avg_processing_time': avg_pt,
        'top_candidates': top_candidates,
        'total_searches': total_searches,
        'total_candidates': total_candidates,
        'today_searches': today_searches,
        'score_labels': score_labels,
        'score_values': score_values,
        'has_data': total_searches > 0,
    })
