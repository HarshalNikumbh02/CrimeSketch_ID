"""
CrimeSketch-ID - Search History Views
"""
import logging
from django.shortcuts import render, redirect
from django.contrib import messages
from accounts.decorators import login_required
from core.database import get_collection

logger = logging.getLogger(__name__)


@login_required
def history_list(request):
    col = get_collection('search_history')
    search_type_f = request.GET.get('search_type', '').strip()
    status_f = request.GET.get('status', '').strip()
    query = {}
    if request.mongo_user.get('role') != 'admin':
        query['user'] = request.mongo_user.get('username')
    if search_type_f:
        query['search_type'] = search_type_f
    if status_f:
        query['status'] = status_f
    date_f = request.GET.get('date', '').strip()
    if date_f:
        from datetime import datetime, timedelta
        try:
            day = datetime.strptime(date_f, '%Y-%m-%d')
            query['created_at'] = {'$gte': day, '$lt': day + timedelta(days=1)}
        except ValueError:
            messages.warning(request, 'Invalid date filter ignored.')

    searches = list(col.find(query).sort('created_at', -1).limit(200))
    for s in searches:
        s['_id'] = str(s['_id'])
        pt = s.get('processing_time')
        if pt is not None:
            s['processing_time_display'] = f"{pt:.2f}s" if pt >= 1 else f"{int(pt*1000)}ms"
        else:
            s['processing_time_display'] = '—'

    return render(request, 'history/list.html', {
        'searches': searches,
        'search_type_f': search_type_f,
        'status_f': status_f,
        'date_f': date_f,
    })


@login_required
def history_detail(request, search_id):
    search_col = get_collection('search_history')
    faces_col = get_collection('detected_faces')
    results_col = get_collection('search_results')
    candidates_col = get_collection('candidates')

    search = search_col.find_one({'search_id': search_id})
    if not search:
        messages.error(request, 'Search record not found.')
        return redirect('history_list')

    # Access control: non-admins can only see their own searches
    if (request.mongo_user.get('role') != 'admin' and
            search.get('user') != request.mongo_user.get('username')):
        messages.error(request, 'Access denied.')
        return redirect('history_list')

    search['_id'] = str(search['_id'])

    # Fetch detected faces with their results
    faces = list(faces_col.find({'search_id': search_id}).sort('face_index', 1))
    enriched_faces = []
    for face in faces:
        face['_id'] = str(face['_id'])
        face_results = list(results_col.find({'detected_face_id': face.get('face_doc_id')}).sort('rank', 1))
        enriched_results = []
        for res in face_results:
            res['_id'] = str(res['_id'])
            cand = candidates_col.find_one({'candidate_id': res['candidate_id']})
            if cand:
                res['candidate_name'] = cand.get('name', 'Unknown')
                res['candidate_image'] = cand.get('reference_image_path', '')
                res['candidate_gender'] = cand.get('gender', '')
            else:
                res['candidate_name'] = 'Unknown'
                res['candidate_image'] = ''
                res['candidate_gender'] = ''
            enriched_results.append(res)
        face['results'] = enriched_results
        enriched_faces.append(face)

    pt = search.get('processing_time')
    search['processing_time_display'] = (
        f"{pt:.2f}s" if pt and pt >= 1 else (f"{int(pt*1000)}ms" if pt else '—')
    )

    return render(request, 'history/detail.html', {
        'search': search,
        'faces': enriched_faces,
    })
