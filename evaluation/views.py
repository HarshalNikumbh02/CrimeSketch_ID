"""
CrimeSketch-ID - Evaluation Views
Admin-only. Runs real accuracy evaluation on a configured dataset.
"""
import os
import time
import logging
from datetime import datetime
from django.shortcuts import render, redirect
from django.contrib import messages
from django.conf import settings
from accounts.decorators import admin_required
from core.database import get_collection
from core.preprocessing.image_preprocessor import preprocess_image_for_search
from core.embeddings.face_encoder import extract_embedding_with_model
from core.matching.similarity_engine import rank_candidates, embedding_to_list
from core.utils.helpers import generate_id, get_timestamp

logger = logging.getLogger(__name__)


@admin_required
def evaluation_view(request):
    runs_col = get_collection('evaluation_runs')
    runs = list(runs_col.find().sort('created_at', -1).limit(20))
    for r in runs:
        r['_id'] = str(r['_id'])

    # Check if eval dataset folder exists
    eval_dir = os.path.join(settings.BASE_DIR, 'eval_dataset')
    has_dataset = os.path.isdir(eval_dir) and bool(os.listdir(eval_dir))

    return render(request, 'evaluation/dashboard.html', {
        'runs': runs,
        'has_dataset': has_dataset,
        'eval_dir': eval_dir,
        'case_study_note': True,
    })


@admin_required
def run_evaluation(request):
    """
    Run evaluation using images in eval_dataset/ folder.
    Each subdirectory name = candidate_id, images inside = query images.
    """
    if request.method != 'POST':
        return redirect('evaluation')

    eval_dir = os.path.join(settings.BASE_DIR, 'eval_dataset')
    if not os.path.isdir(eval_dir):
        messages.error(request, f'Evaluation dataset directory not found: {eval_dir}')
        return redirect('evaluation')

    candidates_col = get_collection('candidates')
    all_candidates = list(candidates_col.find(
        {'status': 'active', 'embedding': {'$exists': True, '$ne': None}},
        {'candidate_id': 1, 'name': 1, 'embedding': 1, 'embedding_model': 1, 'gender': 1, 'age': 1,
         'description': 1, 'reference_image_path': 1}
    ))

    if not all_candidates:
        messages.error(request, 'No candidates with embeddings found. Please add candidates first.')
        return redirect('evaluation')

    name = request.POST.get('eval_name', f'Eval {datetime.utcnow().strftime("%Y-%m-%d %H:%M")}')
    top_k_values = [1, 5, 10, 50]

    query_count = 0
    correct_at = {k: 0 for k in top_k_values}
    times = []
    errors = []

    # Scan eval_dataset/<candidate_id>/<query_images>
    for cand_id_dir in os.listdir(eval_dir):
        cand_path = os.path.join(eval_dir, cand_id_dir)
        if not os.path.isdir(cand_path):
            continue

        # Match directory name to a candidate_id
        matched_cand = candidates_col.find_one({'candidate_id': cand_id_dir})
        if not matched_cand:
            logger.warning(f"Eval: no candidate found for directory '{cand_id_dir}'")
            continue

        for img_file in os.listdir(cand_path):
            if not any(img_file.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.webp']):
                continue

            img_path = os.path.join(cand_path, img_file)
            t0 = time.time()
            try:
                prep = preprocess_image_for_search(img_path, max_faces=1)
                if not prep['success'] or not prep['faces']:
                    errors.append(f"{img_file}: no face detected")
                    continue

                embedding, used_model = extract_embedding_with_model(prep['faces'][0]['face_bgr'])
                ranked = rank_candidates(embedding, all_candidates, metric='cosine', top_k=50, model_name=used_model)
                elapsed = time.time() - t0
                times.append(elapsed)
                query_count += 1

                ranked_ids = [r['candidate_id'] for r in ranked]
                for k in top_k_values:
                    if cand_id_dir in ranked_ids[:k]:
                        correct_at[k] += 1

            except Exception as e:
                errors.append(f"{img_file}: {str(e)}")
                logger.error(f"Eval error on {img_file}: {e}")

    if query_count == 0:
        messages.error(request, 'No valid query images processed. Check dataset structure.')
        return redirect('evaluation')

    acc = {k: round(correct_at[k] / query_count * 100, 2) for k in top_k_values}
    avg_time = round(sum(times) / len(times), 3) if times else 0

    run_doc = {
        'run_id': generate_id('EVAL'),
        'name': name,
        'dataset_size': len(all_candidates),
        'query_count': query_count,
        'top_1_accuracy': acc[1],
        'top_5_accuracy': acc[5],
        'top_10_accuracy': acc[10],
        'top_50_accuracy': acc[50],
        'average_search_time': avg_time,
        'notes': f"Errors: {len(errors)}. " + ('; '.join(errors[:5]) if errors else ''),
        'created_at': get_timestamp(),
    }
    get_collection('evaluation_runs').insert_one(run_doc)
    messages.success(request, f'Evaluation complete. {query_count} queries processed.')
    return redirect('evaluation')
