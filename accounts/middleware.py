"""
CrimeSketch-ID - Auth Middleware
Attaches the current user to every request from session data.
"""
from accounts.mongo_auth import get_user_by_id


class MongoAuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user_id = request.session.get('user_id')
        if user_id:
            user = get_user_by_id(user_id)
            # a deactivated (or deleted) account loses access immediately, even with a valid session cookie
            request.mongo_user = user if user and user.get('is_active', True) else None
        else:
            request.mongo_user = None
        response = self.get_response(request)
        return response
