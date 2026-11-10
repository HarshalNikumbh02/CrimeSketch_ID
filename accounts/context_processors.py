"""
Template context processors. Makes the current user available everywhere and, for the admin, the list of
workspaces for the switcher plus a note when they are working inside a client's workspace.
"""
import logging

from core import database, workspace

logger = logging.getLogger(__name__)


def user_context(request):
    user = getattr(request, 'mongo_user', None)
    ctx = {'current_user': user}
    if user and user.get('role') == 'admin' and user.get('user_id'):
        try:
            rows = database.get_collection('users').find({}, {'user_id': 1, 'username': 1, 'role': 1}).sort('username', 1)
            spaces = [{'user_id': u['user_id'], 'username': u['username'], 'role': u.get('role')}
                      for u in rows if u.get('user_id')]
            active = workspace.active_id(request)
            ctx.update({
                'workspaces': spaces, 'active_workspace_id': active,
                'viewing_other_workspace': active != user['user_id'],
                'active_workspace_name': next((w['username'] for w in spaces if w['user_id'] == active), ''),
            })
        except Exception:                      # never break a page because the switcher failed
            logger.warning('Workspace switcher unavailable', exc_info=True)
    return ctx
