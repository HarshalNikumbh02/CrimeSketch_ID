"""
CrimeSketch-ID - Candidate Management Views
CRUD operations for reference candidates in MongoDB.
"""
import logging
import time
from django.shortcuts import render, redirect
from django.contrib import messages
from django.http import JsonResponse
from accounts.decorators import login_required, admin_required
from core.database import get_collection
from core.utils.helpers import (
    generate_id, get_timestamp, validate_image_file,
    save_uploaded_image, save_face_image
)
from core.preprocessing.image_preprocessor import preprocess_image_for_search
from core.embeddings.face_encoder import extract_embedding_with_model, EmbeddingModelUnavailable
from core.matching.similarity_engine import embedding_to_list

from search.search_service import invalidate_cache
from core import workspace
from core.utils.purge import purge_candidates

logger = logging.getLogger(__name__)


def _process_candidate_image(file_obj, subfolder='candidates'):
    """
    Process uploaded candidate image: detect face, extract embedding.
    Returns (face_path, embedding_list, model_name, error_str)
    """
    try:
        img_data = file_obj.read()
        result = preprocess_image_for_search(img_data, max_faces=1)
        if not result['success'] or not result['faces']:
            return None, None, None, result.get('error', 'No face detected in the uploaded image.')

        face_data = result['faces'][0]
        face_bgr = face_data['face_bgr']

        # Save face crop
        face_path = save_face_image(face_bgr, subfolder=subfolder, prefix='cand')

        # Extract real embedding
        embedding, model_name = extract_embedding_with_model(face_bgr)
        return face_path, embedding_to_list(embedding), model_name, None
    except EmbeddingModelUnavailable as e:
        return None, None, None, str(e)
    except Exception as e:
        logger.error(f"Candidate image processing error: {e}", exc_info=True)
        return None, None, None, "The image could not be processed."


@login_required
def candidate_list(request):
    col = get_collection('candidates')
    search_q = request.GET.get('q', '').strip()
    gender_f = request.GET.get('gender', '').strip()
    status_f = request.GET.get('status', '').strip()

    query = {}
    if search_q:
        import re
        query['$or'] = [
            {'name': {'$regex': search_q, '$options': 'i'}},
            {'candidate_id': {'$regex': search_q, '$options': 'i'}},
        ]
    if gender_f:
        query['gender'] = gender_f
    if status_f:
        query['status'] = status_f

    candidates = list(col.find(workspace.scope(request, query or None)).sort('created_at', -1))
    for c in candidates:
        c['_id'] = str(c['_id'])

    return render(request, 'candidates/list.html', {
        'candidates': candidates,
        'search_q': search_q,
        'gender_f': gender_f,
        'status_f': status_f,
        'total': len(candidates),
    })


@login_required
def candidate_add(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        age = request.POST.get('age', '').strip()
        gender = request.POST.get('gender', '').strip()
        description = request.POST.get('description', '').strip()
        notes = request.POST.get('notes', '').strip()
        image_file = request.FILES.get('reference_image')

        errors = []
        if not name:
            errors.append('Name is required.')
        if not image_file:
            errors.append('Reference image is required.')
        else:
            valid, err = validate_image_file(image_file)
            if not valid:
                errors.append(err)

        if errors:
            for e in errors:
                messages.error(request, e)
            return render(request, 'candidates/add.html')

        # Save original image
        img_path = save_uploaded_image(image_file, subfolder=f'candidates/{workspace.active_id(request)}')

        # Reset file pointer for processing
        image_file.seek(0)
        face_path, embedding, emb_model, proc_error = _process_candidate_image(image_file, subfolder=f'candidates/{workspace.active_id(request)}')

        if proc_error:
            messages.error(request, f'Face detection failed: {proc_error}')
            return render(request, 'candidates/add.html')

        col = get_collection('candidates')
        candidate = {
            'owner_id': workspace.active_id(request),
            'candidate_id': generate_id('CAND'),
            'name': name,
            'age': age,
            'gender': gender,
            'description': description,
            'notes': notes,
            'reference_image': img_path,
            'reference_image_path': img_path,
            'face_image_path': face_path,
            'embedding': embedding,
            'embedding_model': emb_model,
            'status': 'active',
            'created_at': get_timestamp(),
            'updated_at': get_timestamp(),
        }
        col.insert_one(candidate)
        invalidate_cache()
        messages.success(request, f'Candidate "{name}" added successfully with facial embedding extracted.')
        return redirect('candidate_list')

    return render(request, 'candidates/add.html')


@login_required
def candidate_detail(request, candidate_id):
    col = get_collection('candidates')
    candidate = col.find_one(workspace.scope(request, {'candidate_id': candidate_id}))
    if not candidate:
        messages.error(request, 'Candidate not found.')
        return redirect('candidate_list')
    candidate['_id'] = str(candidate['_id'])
    has_embedding = bool(candidate.get('embedding'))
    return render(request, 'candidates/detail.html', {
        'candidate': candidate,
        'has_embedding': has_embedding,
        'embedding_dim': len(candidate.get('embedding', [])),
    })


@login_required
def candidate_edit(request, candidate_id):
    col = get_collection('candidates')
    candidate = col.find_one(workspace.scope(request, {'candidate_id': candidate_id}))
    if not candidate:
        messages.error(request, 'Candidate not found.')
        return redirect('candidate_list')
    candidate['_id'] = str(candidate['_id'])

    if request.method == 'POST':
        update = {
            'name': request.POST.get('name', candidate['name']).strip(),
            'age': request.POST.get('age', candidate.get('age', '')).strip(),
            'gender': request.POST.get('gender', candidate.get('gender', '')).strip(),
            'description': request.POST.get('description', candidate.get('description', '')).strip(),
            'notes': request.POST.get('notes', candidate.get('notes', '')).strip(),
            'status': request.POST.get('status', candidate.get('status', 'active')).strip(),
            'updated_at': get_timestamp(),
        }

        image_file = request.FILES.get('reference_image')
        if image_file:
            valid, err = validate_image_file(image_file)
            if not valid:
                messages.error(request, err)
                return render(request, 'candidates/edit.html', {'candidate': candidate})

            img_path = save_uploaded_image(image_file, subfolder=f'candidates/{workspace.active_id(request)}')
            image_file.seek(0)
            face_path, embedding, emb_model, proc_error = _process_candidate_image(image_file, subfolder=f'candidates/{workspace.active_id(request)}')
            if proc_error:
                messages.error(request, f'Face detection failed: {proc_error}')
                return render(request, 'candidates/edit.html', {'candidate': candidate})

            update['reference_image'] = img_path
            update['reference_image_path'] = img_path
            update['face_image_path'] = face_path
            update['embedding'] = embedding
            update['embedding_model'] = emb_model

        col.update_one({'candidate_id': candidate_id}, {'$set': update})
        invalidate_cache()
        messages.success(request, f'Candidate updated successfully.')
        return redirect('candidate_detail', candidate_id=candidate_id)

    return render(request, 'candidates/edit.html', {'candidate': candidate})


@login_required
def candidate_delete(request, candidate_id):
    if request.method == 'POST':
        col = get_collection('candidates')
        owned = col.find_one(workspace.scope(request, {'candidate_id': candidate_id}), {'candidate_id': 1})
        removed = purge_candidates([candidate_id]) if owned else 0      # record + its stored images
        invalidate_cache()
        if removed:
            messages.success(request, 'Candidate deleted.')
        else:
            messages.error(request, 'Candidate not found.')
        return redirect('candidate_list')
    candidate = get_collection('candidates').find_one(workspace.scope(request, {'candidate_id': candidate_id}))
    if not candidate:
        return redirect('candidate_list')
    candidate['_id'] = str(candidate['_id'])
    return render(request, 'candidates/delete_confirm.html', {'candidate': candidate})


@login_required
def regenerate_embedding(request, candidate_id):
    """Regenerate embedding for a candidate (admin only)."""
    if request.method != 'POST':
        return redirect('candidate_detail', candidate_id=candidate_id)

    col = get_collection('candidates')
    candidate = col.find_one(workspace.scope(request, {'candidate_id': candidate_id}))
    if not candidate:
        messages.error(request, 'Candidate not found.')
        return redirect('candidate_list')

    img_path = candidate.get('reference_image_path') or candidate.get('reference_image')
    if not img_path:
        messages.error(request, 'No reference image found.')
        return redirect('candidate_detail', candidate_id=candidate_id)

    from django.conf import settings
    import os
    abs_path = os.path.join(settings.MEDIA_ROOT, img_path)
    if not os.path.exists(abs_path):
        messages.error(request, 'Image file not found on disk.')
        return redirect('candidate_detail', candidate_id=candidate_id)

    result = preprocess_image_for_search(abs_path, max_faces=1)
    if not result['success']:
        messages.error(request, f"Face detection failed: {result.get('error')}")
        return redirect('candidate_detail', candidate_id=candidate_id)

    face_data = result['faces'][0]
    try:
        embedding, emb_model = extract_embedding_with_model(face_data['face_bgr'])
    except EmbeddingModelUnavailable as e:
        messages.error(request, str(e))
        return redirect('candidate_detail', candidate_id=candidate_id)
    face_path = save_face_image(face_data['face_bgr'], subfolder=f'candidates/{workspace.active_id(request)}', prefix='cand')

    col.update_one(
        {'candidate_id': candidate_id},
        {'$set': {
            'embedding': embedding_to_list(embedding),
            'embedding_model': emb_model,
            'face_image_path': face_path,
            'updated_at': get_timestamp(),
        }}
    )
    invalidate_cache()
    messages.success(request, 'Embedding regenerated successfully.')
    return redirect('candidate_detail', candidate_id=candidate_id)
