"""
CrimeSketch-ID - Template Context Processors
Makes the current user available in all templates.
"""


def user_context(request):
    return {
        'current_user': getattr(request, 'mongo_user', None),
    }
