"""
CrimeSketch-ID - MongoDB Database Connection
Central MongoDB connection management using PyMongo.
"""
import logging
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from django.conf import settings

logger = logging.getLogger(__name__)

_client = None
_db = None


def get_client():
    """Return a cached MongoClient instance."""
    global _client
    if _client is None:
        try:
            _client = MongoClient(
                settings.MONGODB_URI,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
                socketTimeoutMS=30000,
            )
            # Verify connection
            _client.admin.command('ping')
            logger.info("MongoDB connection established.")
        except (ConnectionFailure, ServerSelectionTimeoutError) as e:
            logger.error(f"MongoDB connection failed: {e}")
            raise
    return _client


def get_db():
    """Return the application database."""
    global _db
    if _db is None:
        client = get_client()
        _db = client[settings.MONGODB_NAME]
    return _db


def get_collection(name):
    """Return a named collection from the application database."""
    return get_db()[name]


def ping_database():
    """Return True if MongoDB is reachable, False otherwise."""
    try:
        client = get_client()
        client.admin.command('ping')
        return True
    except Exception:
        return False


def ensure_indexes():
    """Create indexes for all collections."""
    try:
        db = get_db()
        db.candidates.create_index('candidate_id', unique=True)
        db.candidates.create_index('status')
        db.search_history.create_index('search_id', unique=True)
        db.search_history.create_index('created_at')
        db.search_history.create_index('search_type')
        db.detected_faces.create_index('search_id')
        db.search_results.create_index([('search_id', 1), ('rank', 1)])
        db.search_results.create_index('candidate_id')
        db.users.create_index('username', unique=True)
        logger.info("MongoDB indexes ensured.")
    except Exception as e:
        logger.warning(f"Index creation warning: {e}")
