"""
Per-client workspaces.

Every candidate, search, detected face and ranked result belongs to exactly ONE owner (a user_id).
  * A client only ever sees and changes data they own.
  * The single admin works in their own workspace by default and can switch into any client's
    workspace (kept in the session). Everything then behaves exactly as it does for that client.
  * Data created before workspaces existed has no owner_id and counts as the admin's own.
Uses database.get_collection (attribute access) so tests can substitute the database.
"""
from core import database

LEGACY = 'legacy'


def user_id(request):
    return request.mongo_user['user_id']


def is_admin(request):
    return request.mongo_user.get('role') == 'admin'


def active_id(request):
    """The workspace this request works in. Clients: always their own. Admin: the one chosen, else own."""
    me = user_id(request)
    if not is_admin(request):
        return me
    chosen = request.session.get('workspace_id')
    if chosen and chosen != me and database.get_collection('users').find_one({'user_id': chosen}, {'_id': 1}):
        return chosen
    return me


def owner_filter(request):
    """MongoDB filter selecting the documents of the active workspace."""
    wid = active_id(request)
    if is_admin(request) and wid == user_id(request):
        return {'$or': [{'owner_id': wid}, {'owner_id': {'$exists': False}}]}      # + pre-workspace data
    return {'owner_id': wid}


def scope(request, extra=None):
    """owner_filter combined with any extra conditions."""
    base = owner_filter(request)
    return {'$and': [base, extra]} if extra else base


def can_access(request, owner):
    """May this user open a document owned by `owner`? Admin: any. Others: only their own."""
    return is_admin(request) or (owner is not None and owner == user_id(request))


def owner_dir(owner):
    """Folder name used for an owner's files under MEDIA_ROOT."""
    return owner or LEGACY
