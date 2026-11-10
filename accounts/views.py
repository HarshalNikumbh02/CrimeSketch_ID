"""
CrimeSketch-ID - Account Views
Login, logout, profile, settings.
"""
from django.shortcuts import render, redirect
from django.contrib import messages
from accounts.mongo_auth import authenticate, get_user_by_id, hash_password
from accounts.decorators import login_required, admin_required
from core.database import get_collection, ping_database
from core.utils.helpers import get_timestamp
from django.conf import settings


def login_view(request):
    if request.mongo_user:
        return redirect('/dashboard/')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        if not username or not password:
            messages.error(request, 'Please provide both username and password.')
            return render(request, 'accounts/login.html')

        if not ping_database():
            messages.error(request, 'Unable to connect to MongoDB. Please verify the database is running.')
            return render(request, 'accounts/login.html')

        user = authenticate(username, password)
        if user:
            request.session['user_id'] = user['user_id']
            request.session.modified = True
            messages.success(request, f'Welcome back, {user["username"]}!')
            return redirect('/dashboard/')
        else:
            messages.error(request, 'Invalid username or password.')

    return render(request, 'accounts/login.html')


def logout_view(request):
    request.session.flush()
    messages.info(request, 'You have been logged out.')
    return redirect('/login/')


@login_required
def profile_view(request):
    user = request.mongo_user

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'change_password':
            current = request.POST.get('current_password', '')
            new_pw = request.POST.get('new_password', '')
            confirm = request.POST.get('confirm_password', '')

            from accounts.mongo_auth import verify_password
            if not verify_password(current, user.get('password_hash', '')):
                messages.error(request, 'Current password is incorrect.')
            elif len(new_pw) < 8:
                messages.error(request, 'New password must be at least 8 characters.')
            elif new_pw != confirm:
                messages.error(request, 'New passwords do not match.')
            else:
                get_collection('users').update_one(
                    {'user_id': user['user_id']},
                    {'$set': {'password_hash': hash_password(new_pw), 'updated_at': get_timestamp()}}
                )
                messages.success(request, 'Password changed successfully.')

        elif action == 'update_email':
            email = request.POST.get('email', '').strip()
            get_collection('users').update_one(
                {'user_id': user['user_id']},
                {'$set': {'email': email, 'updated_at': get_timestamp()}}
            )
            messages.success(request, 'Email updated.')

    user = get_user_by_id(user['user_id'])
    return render(request, 'accounts/profile.html', {'user_profile': user})


@login_required
def settings_view(request):
    settings_col = get_collection('system_settings')
    sys_settings = settings_col.find_one({'key': 'main'}) or {}

    if request.method == 'POST':
        if request.mongo_user.get('role') != 'admin':
            messages.error(request, 'Only admins can change system settings.')
        else:
            try:
                top_k = int(request.POST.get('top_k', 5))
                max_faces = int(request.POST.get('max_webcam_faces', 10))
            except ValueError:
                messages.error(request, 'Top K and Maximum Webcam Faces must be numbers.')
                return redirect('/settings/')
            top_k = top_k if top_k in (5, 10, 50) else 5
            max_faces = max(1, min(10, max_faces))
            metric = request.POST.get('similarity_metric', 'cosine')
            if metric not in ('cosine', 'euclidean'):
                metric = 'cosine'
            system_name = request.POST.get('system_name', 'CrimeSketch-ID').strip()[:60] or 'CrimeSketch-ID'
            thresholds = {}
            for field, label in (('match_threshold', 'Match threshold'), ('sketch_threshold', 'Sketch match threshold')):
                raw_thr = request.POST.get(field, '').strip()
                thresholds[field] = None   # blank = automatic (model default)
                if raw_thr:
                    try:
                        thresholds[field] = float(raw_thr)
                        if not 0.05 <= thresholds[field] <= 0.95:
                            raise ValueError
                    except ValueError:
                        messages.error(request, f'{label} must be a number between 0.05 and 0.95 (or blank for automatic).')
                        return redirect('/settings/')

            settings_col.update_one(
                {'key': 'main'},
                {'$set': {
                    'key': 'main',
                    'top_k': top_k,
                    'max_webcam_faces': max_faces,
                    'similarity_metric': metric,
                    'system_name': system_name,
                    'match_threshold': thresholds['match_threshold'],
                    'sketch_threshold': thresholds['sketch_threshold'],
                    'updated_at': get_timestamp(),
                }},
                upsert=True
            )
            from search.search_service import invalidate_cache
            invalidate_cache()
            messages.success(request, 'Settings saved.')

    sys_settings = settings_col.find_one({'key': 'main'}) or {}
    context = {
        'top_k': sys_settings.get('top_k', settings.TOP_K_RESULTS),
        'max_webcam_faces': sys_settings.get('max_webcam_faces', settings.MAX_WEBCAM_FACES),
        'similarity_metric': sys_settings.get('similarity_metric', settings.SIMILARITY_METRIC),
        'system_name': sys_settings.get('system_name', 'CrimeSketch-ID'),
        'match_threshold': sys_settings.get('match_threshold'),
        'sketch_threshold': sys_settings.get('sketch_threshold'),
    }
    return render(request, 'accounts/settings.html', context)


def help_view(request):
    return render(request, 'accounts/help.html')


def about_view(request):
    return render(request, 'accounts/about.html')


# ───────────────────────── User management (admin only) ─────────────────────────
@admin_required
def users_view(request):
    from accounts.mongo_auth import list_users, MIN_PASSWORD, count_workspace
    users = list_users()
    for u in users:
        u['workspace'] = count_workspace(u['user_id'])
    return render(request, 'accounts/users.html', {
        'users': users, 'min_password': MIN_PASSWORD, 'me': request.mongo_user['user_id'],
        'multiple_admins': sum(1 for u in users if u.get('role') == 'admin') > 1,
    })


@admin_required
def user_create(request):
    from accounts.mongo_auth import create_user
    if request.method != 'POST':
        return redirect('/users/')
    try:
        user = create_user(
            username=request.POST.get('username', ''), password=request.POST.get('password', ''),
            email=request.POST.get('email', ''), role='operator')      # the UI only creates clients; one admin only
        messages.success(request, f"Client account '{user['username']}' created. "
                                  "Give them the password through a private channel.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect('/users/')


@admin_required
def user_toggle(request, user_id):
    from accounts.mongo_auth import set_user_active, get_user_by_id
    if request.method != 'POST':
        return redirect('/users/')
    target = get_user_by_id(user_id)
    try:
        updated = set_user_active(user_id, not (target or {}).get('is_active', True),
                                  acting_user_id=request.mongo_user['user_id'])
        messages.success(request, f"Account '{updated['username']}' is now "
                                  f"{'active' if updated['is_active'] else 'deactivated'}.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect('/users/')


@admin_required
def user_password(request, user_id):
    from accounts.mongo_auth import set_user_password
    if request.method != 'POST':
        return redirect('/users/')
    try:
        done = set_user_password(user_id, request.POST.get('password', ''))
        messages.success(request, f"Password for '{done['username']}' was changed.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect('/users/')


@admin_required
def user_delete(request, user_id):
    """GET: confirmation page. POST: permanently delete the account (and optionally their whole workspace)."""
    from accounts.mongo_auth import delete_user, count_workspace
    me = request.mongo_user['user_id']
    target = get_collection('users').find_one({'user_id': user_id}, {'password_hash': 0})
    if not target:
        messages.error(request, 'User not found.')
        return redirect('/users/')
    if request.method == 'POST':
        try:
            done = delete_user(user_id, acting_user_id=me, delete_data=request.POST.get('delete_data') == 'on')
            if done['candidates_deleted'] or done['searches_deleted']:
                extra = (f" Their workspace was deleted: {done['candidates_deleted']} reference person(s) and "
                         f"{done['searches_deleted']} search(es).")
            elif done['candidates_moved'] or done['searches_moved']:
                extra = (f" Their {done['candidates_moved']} reference person(s) and {done['searches_moved']} search(es) "
                         "were moved to your workspace.")
            else:
                extra = ''
            messages.success(request, f"Account '{done['username']}' was deleted.{extra}")
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect('/users/')
    return render(request, 'accounts/user_delete.html', {
        'target': target, 'counts': count_workspace(user_id), 'is_self': user_id == me})


@admin_required
def workspace_switch(request):
    """Admin only: work inside a client's workspace (or go back to your own)."""
    if request.method == 'POST':
        me = request.mongo_user['user_id']
        target = request.POST.get('user_id', '')
        if not target or target == me:
            request.session.pop('workspace_id', None)
        elif get_collection('users').find_one({'user_id': target}, {'_id': 1}):
            request.session['workspace_id'] = target
        else:
            messages.error(request, 'That account no longer exists.')
    nxt = request.POST.get('next', '/dashboard/')
    if not nxt.startswith('/') or nxt.startswith('//') or '\\' in nxt:      # only local paths
        nxt = '/dashboard/'
    return redirect(nxt)
