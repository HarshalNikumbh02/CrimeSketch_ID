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


def authenticate(username: str, password: str):
    """
    Authenticate a user against MongoDB users collection.
    Returns user dict on success, None on failure.
    """
    try:
        users = get_collection('users')
        user = users.find_one({'username': username, 'is_active': True})
        if user and verify_password(password, user.get('password_hash', '')):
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
    users = list(get_collection('users').find({}, {'password_hash': 0}).sort('created_at', 1))
    for u in users:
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
