"""
CrimeSketch-ID - Search Views
Sketch/image search and live webcam search.
"""
import base64
import json
import logging
import numpy as np
import cv2
from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from accounts.decorators import login_required
from core.utils.helpers import validate_image_file, save_uploaded_image
from search.search_service import run_search

logger = logging.getLogger(__name__)


@login_required
def sketch_search_view(request):
    """GET: show sketch upload form. POST: run analysis."""
    if request.method == 'POST':
        image_file = request.FILES.get('sketch_image')
        search_type = request.POST.get('search_type', 'IMAGE')

        if not image_file:
            from django.contrib import messages
            messages.error(request, 'Please select an image to upload.')
            return render(request, 'search/sketch.html')

        valid, err = validate_image_file(image_file)
        if not valid:
            from django.contrib import messages
            messages.error(request, err)
            return render(request, 'search/sketch.html')

        original_filename = image_file.name
        img_data = image_file.read()

        result = run_search(
            image_source=img_data,
            search_type=search_type,
            user=request.mongo_user,
            original_filename=original_filename,
        )

        # Save the uploaded image for display
        from io import BytesIO
        from django.core.files.uploadedfile import InMemoryUploadedFile
        img_rel_path = None
        try:
            from django.conf import settings
            import os, uuid
            fname = f"{uuid.uuid4().hex}.jpg"
            rel = f"searches/{fname}"
            abs_p = os.path.join(settings.MEDIA_ROOT, rel)
            os.makedirs(os.path.dirname(abs_p), exist_ok=True)
            with open(abs_p, 'wb') as f:
                f.write(img_data)
            img_rel_path = rel
        except Exception:
            pass

        return render(request, 'search/results.html', {
            'result': result,
            'search_type': search_type,
            'uploaded_image': img_rel_path,
        })

    return render(request, 'search/sketch.html')


@login_required
def webcam_view(request):
    """Live webcam search page."""
    return render(request, 'search/webcam.html')


@login_required
def api_analyze_sketch(request):
    """AJAX endpoint: analyze uploaded sketch/image."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'}, status=405)

    image_file = request.FILES.get('image')
    search_type = request.POST.get('search_type', 'IMAGE')

    if not image_file:
        return JsonResponse({'success': False, 'error': 'No image provided.'})

    valid, err = validate_image_file(image_file)
    if not valid:
        return JsonResponse({'success': False, 'error': err})

    img_data = image_file.read()
    result = run_search(
        image_source=img_data,
        search_type=search_type,
        user=request.mongo_user,
        original_filename=image_file.name,
    )

    if not result['success']:
        return JsonResponse({'success': False, 'error': result.get('error', 'Analysis failed.')})

    return JsonResponse({
        'success': True,
        'search_id': result['search_id'],
        'processing_time': result['processing_time'],
        'total_faces': len(result['faces']),
        'results': result['faces'],
        'truncated': result.get('truncated', False),
        'max_faces': result.get('max_faces'),
        'redirect_url': f"/history/{result['search_id']}/",
    })


@login_required
def api_analyze_webcam(request):
    """AJAX endpoint: analyze captured webcam frame."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'}, status=405)

    try:
        data = json.loads(request.body)
        frame_b64 = data.get('frame_data', '')
        if not frame_b64:
            return JsonResponse({'success': False, 'error': 'No frame data provided.'})

        # Decode base64 frame
        if ',' in frame_b64:
            frame_b64 = frame_b64.split(',')[1]

        frame_bytes = base64.b64decode(frame_b64)
        arr = np.frombuffer(frame_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)

        if img is None:
            return JsonResponse({'success': False, 'error': 'Could not decode webcam frame.'})

        result = run_search(
            image_source=img,
            search_type='WEBCAM',
            user=request.mongo_user,
            original_filename='webcam_frame.jpg',
        )

        if not result['success']:
            return JsonResponse({'success': False, 'error': result.get('error', 'Analysis failed.')})

        # Build annotated frame with bounding boxes
        annotated_b64 = None
        try:
            from core.utils.helpers import draw_face_boxes, image_to_base64
            bboxes = [f['bbox'] for f in result['faces'] if f.get('bbox')]
            if bboxes:
                annotated = draw_face_boxes(img, bboxes)
                annotated_b64 = image_to_base64(annotated)
        except Exception as e:
            logger.warning(f"Annotation failed (non-critical): {e}")

        return JsonResponse({
            'success': True,
            'search_id': result['search_id'],
            'processing_time': result['processing_time'],
            'total_faces': len(result['faces']),
            'results': result['faces'],
            'annotated_frame': annotated_b64,
            'truncated': result.get('truncated', False),
            'max_faces': result.get('max_faces'),
            'candidates_searched': result.get('candidates_searched', 0),
        })

    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON payload.'})
    except Exception as e:
        logger.error(f"Webcam analysis error: {e}", exc_info=True)
        return JsonResponse({'success': False, 'error': 'An unexpected server error occurred.'})


@login_required
def api_stream_frame(request):
    """
    POST /api/webcam/stream/  (multipart: frame=<jpeg blob>, match=0|1, persist=0|1)
    Continuous live analysis: returns face boxes (+ top-3 candidates) for one video frame.
    Nothing is stored unless persist=1, and then at most once every few seconds.
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'}, status=405)
    frame = request.FILES.get('frame')
    if not frame:
        return JsonResponse({'success': False, 'error': 'No frame received.'})
    if frame.size > 2 * 1024 * 1024:
        return JsonResponse({'success': False, 'error': 'Frame too large.'})
    img = cv2.imdecode(np.frombuffer(frame.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return JsonResponse({'success': False, 'error': 'Could not decode frame.'})
    try:
        from search.search_service import analyze_live_frame
        result = analyze_live_frame(
            img, request.mongo_user,
            match=request.POST.get('match', '1') == '1',
            persist=request.POST.get('persist', '0') == '1')
    except Exception:
        logger.error('Live analysis failed', exc_info=True)
        return JsonResponse({'success': False, 'error': 'Live analysis failed. Check that MongoDB is running.'})
    return JsonResponse(result)


@login_required
def api_candidates(request):
    """GET /api/candidates/ - candidate list (no embeddings)."""
    from core.database import get_collection
    docs = get_collection('candidates').find({}, {'embedding': 0})
    data = []
    for d in docs:
        d['_id'] = str(d['_id'])
        d['created_at'] = d['created_at'].isoformat() if d.get('created_at') else None
        d['updated_at'] = d['updated_at'].isoformat() if d.get('updated_at') else None
        data.append(d)
    return JsonResponse({'success': True, 'candidates': data})


@login_required
def api_search_detail(request, search_id):
    """GET /api/search/<id>/ - one search with faces and ranked results."""
    from core.database import get_collection
    search = get_collection('search_history').find_one({'search_id': search_id})
    if not search:
        return JsonResponse({'success': False, 'error': 'Search not found.'}, status=404)
    if request.mongo_user.get('role') != 'admin' and search.get('user') != request.mongo_user.get('username'):
        return JsonResponse({'success': False, 'error': 'Access denied.'}, status=403)
    search['_id'] = str(search['_id'])
    search['created_at'] = search['created_at'].isoformat() if search.get('created_at') else None
    faces = []
    for f in get_collection('detected_faces').find({'search_id': search_id}, {'embedding': 0}).sort('face_index', 1):
        f['_id'] = str(f['_id'])
        f['created_at'] = f['created_at'].isoformat() if f.get('created_at') else None
        res = []
        for r in get_collection('search_results').find({'detected_face_id': f.get('face_doc_id')}).sort('rank', 1):
            r['_id'] = str(r['_id'])
            r['created_at'] = r['created_at'].isoformat() if r.get('created_at') else None
            res.append(r)
        f['results'] = res
        faces.append(f)
    return JsonResponse({'success': True, 'search': search, 'faces': faces})


@login_required
def compare_view(request, search_id, face_doc_id, candidate_id):
    """Side-by-side comparison of a query face with one ranked reference candidate."""
    from django.contrib import messages
    from core.database import get_collection
    from core.utils.compare import query_crop, candidate_crop

    search = get_collection('search_history').find_one({'search_id': search_id})
    if not search:
        messages.error(request, 'Search record not found.')
        return redirect('/history/')
    if request.mongo_user.get('role') != 'admin' and search.get('user') != request.mongo_user.get('username'):
        messages.error(request, 'Access denied.')
        return redirect('/history/')
    back = f'/history/{search_id}/'

    face = get_collection('detected_faces').find_one({'face_doc_id': face_doc_id, 'search_id': search_id})
    results = list(get_collection('search_results').find({'detected_face_id': face_doc_id}).sort('rank', 1))
    current = next((r for r in results if r.get('candidate_id') == candidate_id), None)
    cand = get_collection('candidates').find_one({'candidate_id': candidate_id}, {'embedding': 0})
    if not face or not current:
        messages.error(request, 'That comparison is not available.')
        return redirect(back)
    if not cand:
        messages.warning(request, 'This candidate has since been removed from the reference database.')
        return redirect(back)

    names = {c['candidate_id']: c for c in get_collection('candidates').find(
        {'candidate_id': {'$in': [r['candidate_id'] for r in results]}}, {'embedding': 0})}
    ranked = []
    for r in results:
        c = names.get(r['candidate_id'])
        if not c:
            continue
        ranked.append({
            'rank': r.get('rank'), 'candidate_id': r['candidate_id'], 'name': c.get('name', 'Unknown'),
            'thumb': c.get('face_image_path') or c.get('reference_image_path'),
            'score': r.get('similarity_score'), 'is_match': r.get('is_match'),
            'url': f'/search/compare/{search_id}/{face_doc_id}/{r["candidate_id"]}/',
            'current': r['candidate_id'] == candidate_id,
        })
    pos = next((i for i, r in enumerate(ranked) if r['current']), 0)
    lead = behind = None
    if ranked and ranked[0]['score'] is not None and ranked[pos]['score'] is not None:
        if pos == 0 and len(ranked) > 1 and ranked[1]['score'] is not None:
            lead = round(ranked[0]['score'] - ranked[1]['score'], 1)
        elif pos > 0:
            behind = round(ranked[0]['score'] - ranked[pos]['score'], 1)

    return render(request, 'search/compare.html', {
        'search': search, 'face': face, 'result': current, 'cand': cand, 'ranked': ranked,
        'prev': ranked[pos - 1] if pos > 0 else None,
        'next': ranked[pos + 1] if pos + 1 < len(ranked) else None,
        'position': pos + 1, 'total': len(ranked), 'face_no': (face.get('face_index') or 0) + 1,
        'q_crop': query_crop(search, face), 'q_full': search.get('image_path'),
        'c_crop': candidate_crop(cand), 'c_full': cand.get('reference_image_path') or cand.get('reference_image'),
        'back': back, 'lead': lead, 'behind': behind,
        'threshold_pct': round(face['match_threshold'] * 100, 1) if face.get('match_threshold') is not None else None,
    })
