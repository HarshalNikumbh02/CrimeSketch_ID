"""
CrimeSketch-ID - MongoDB-backed Authentication
Custom auth system using PyMongo — no Django ORM.
"""
import hashlib
import re
import hmac
import os
import logging
from datetime import datetime
from core.database import get_collection
from core.utils.helpers import generate_id, get_timestamp

logger = logging.getLogger(__name__)

ROLES = ['admin', 'operator']
MIN_PASSWORD = 8
USERNAME_RE = re.compile(r'^[A-Za-z0-9._-]{3,32}$')


def hash_password(password: str) -> str:
    """Hash password using PBKDF2-HMAC-SHA256."""
    salt = os.urandom(32)
    key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 310000)
    return salt.hex() + ':' + key.hex()


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against its stored hash."""
    try:
        salt_hex, key_hex = stored_hash.split(':', 1)
        salt = bytes.fromhex(salt_hex)
        stored_key = bytes.fromhex(key_hex)
        key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 310000)
        return hmac.compare_digest(key, stored_key)
    except Exception:
        return False


def find_user_by_username(username: str, active_only: bool = False):
    """Exact match first; otherwise a case-insensitive match, but only when it is unambiguous."""
    username = (username or '').strip()
    if not username:
        return None
    users = get_collection('users')
    flt = {'is_active': {'$ne': False}} if active_only else {}
    user = users.find_one(dict(flt, username=username))
    if user:
        return user
    matches = list(users.find(dict(flt, username={'$regex': '^' + re.escape(username) + '$', '$options': 'i'})).limit(2))
    return matches[0] if len(matches) == 1 else None


def authenticate(username: str, password: str):
    """
    Authenticate a user against MongoDB users collection.
    Returns user dict on success, None on failure.
    """
    try:
        users = get_collection('users')
        user = find_user_by_username(username, active_only=True)
        if user and verify_password(password, user.get('password_hash', '')):
            if not user.get('user_id'):                      # account created by an older version
                user['user_id'] = generate_id('USR')
                users.update_one({'_id': user['_id']}, {'$set': {'user_id': user['user_id']}})
            users.update_one({'_id': user['_id']}, {'$set': {'last_login': get_timestamp()}})
            return user
    except Exception as e:
        logger.error(f"Authentication error: {e}")
    return None


def create_user(username: str, password: str, email: str = '', role: str = 'operator') -> dict:
    """Create a new user in MongoDB. Returns user dict."""
    username = (username or '').strip()
    email = (email or '').strip()
    if role not in ROLES:
        raise ValueError(f"Invalid role: {role}. Choose from {ROLES}")
    if not USERNAME_RE.match(username):
        raise ValueError('Username must be 3-32 characters: letters, numbers, dot, dash or underscore.')
    if len(password or '') < MIN_PASSWORD:
        raise ValueError(f'Password must be at least {MIN_PASSWORD} characters.')
    if email and ('@' not in email or len(email) > 254):
        raise ValueError('Please enter a valid email address or leave it blank.')
    users = get_collection('users')
    if role == 'admin' and users.count_documents({'role': 'admin'}) >= 1:
        raise ValueError('Only one admin account is allowed. Create a client (operator) account instead.')
    if users.find_one({'username': {'$regex': '^' + re.escape(username) + '$', '$options': 'i'}}):
        raise ValueError(f"Username '{username}' already exists.")
    user = {
        'user_id': generate_id('USR'),
        'username': username,
        'email': email,
        'password_hash': hash_password(password),
        'role': role,
        'is_active': True,
        'created_at': get_timestamp(),
        'last_login': None,
    }
    users.insert_one(user)
    logger.info(f"User '{username}' ({role}) created.")
    return user


def get_user_by_id(user_id: str):
    """Fetch user by user_id field."""
    try:
        return get_collection('users').find_one({'user_id': user_id})
    except Exception:
        return None


def get_user_by_username(username: str):
    """Fetch user by username."""
    try:
        return get_collection('users').find_one({'username': username})
    except Exception:
        return None


def user_count() -> int:
    """Return number of users."""
    try:
        return get_collection('users').count_documents({})
    except Exception:
        return 0


def list_users():
    """All accounts (never including password hashes), oldest first."""
    col = get_collection('users')
    users = list(col.find({}, {'password_hash': 0}).sort('created_at', 1))
    for u in users:
        if not u.get('user_id'):                            # legacy account: give it an id so it can be managed
            u['user_id'] = generate_id('USR')
            col.update_one({'_id': u['_id']}, {'$set': {'user_id': u['user_id']}})
        u['_id'] = str(u['_id'])
    return users


def count_active_admins() -> int:
    return get_collection('users').count_documents({'role': 'admin', 'is_active': True})


def set_user_active(user_id: str, active: bool, acting_user_id: str = None) -> dict:
    """Activate / deactivate an account. Refuses to lock the admin out of their own account or
    to deactivate the last active admin. Returns the updated user (without hash)."""
    users = get_collection('users')
    user = users.find_one({'user_id': user_id})
    if not user:
        raise ValueError('User not found.')
    if not active:
        if acting_user_id and user_id == acting_user_id:
            raise ValueError('You cannot deactivate your own account.')
        if user.get('role') == 'admin' and user.get('is_active', True) and count_active_admins() <= 1:
            raise ValueError('You cannot deactivate the last active admin.')
    users.update_one({'user_id': user_id}, {'$set': {'is_active': bool(active), 'updated_at': get_timestamp()}})
    user['is_active'] = bool(active)
    user.pop('password_hash', None)
    return user


def set_user_password(user_id: str, new_password: str) -> dict:
    if len(new_password or '') < MIN_PASSWORD:
        raise ValueError(f'Password must be at least {MIN_PASSWORD} characters.')
    users = get_collection('users')
    user = users.find_one({'user_id': user_id})
    if not user:
        raise ValueError('User not found.')
    users.update_one({'user_id': user_id}, {'$set': {'password_hash': hash_password(new_password),
                                                     'updated_at': get_timestamp()}})
    return {'user_id': user_id, 'username': user.get('username')}


def count_workspace(owner_id: str) -> dict:
    """How much data a client owns."""
    return {'candidates': get_collection('candidates').count_documents({'owner_id': owner_id}),
            'searches': get_collection('search_history').count_documents({'owner_id': owner_id})}


def delete_user(user_id: str, acting_user_id: str, delete_data: bool = False) -> dict:
    """
    Permanently delete an account.
      delete_data=True  -> also permanently delete their whole workspace: reference people, searches,
                           detected faces, ranked results and every stored image.
      delete_data=False -> hand their workspace over to the acting admin (their searches are relabelled
                           "<name> (deleted)", so a new account with the same name can never inherit them).
    Refuses to delete yourself or the last admin.
    """
    users = get_collection('users')
    user = users.find_one({'user_id': user_id})
    if not user:
        raise ValueError('User not found.')
    if user_id == acting_user_id:
        raise ValueError('You cannot delete your own account.')
    if user.get('role') == 'admin' and users.count_documents({'role': 'admin'}) <= 1:
        raise ValueError('You cannot delete the last admin.')
    if not delete_data and not acting_user_id:
        raise ValueError('Their data can only be handed over to an acting admin.')
    username = user['username']
    if delete_data:
        from core.utils.purge import purge_workspace
        gone, moved = purge_workspace(user_id), {'candidates': 0, 'searches': 0}
    else:
        gone, moved = {'candidates': 0, 'searches': 0}, count_workspace(user_id)
        for name in ('candidates', 'search_history', 'detected_faces', 'search_results'):
            get_collection(name).update_many({'owner_id': user_id}, {'$set': {'owner_id': acting_user_id}})
        get_collection('search_history').update_many({'user': username}, {'$set': {'user': f'{username} (deleted)'}})
    users.delete_one({'user_id': user_id})
    logger.info("User '%s' deleted (data %s).", username, 'purged' if delete_data else 'handed to admin')
    return {'username': username, 'candidates_deleted': gone['candidates'], 'searches_deleted': gone['searches'],
            'candidates_moved': moved['candidates'], 'searches_moved': moved['searches']}
