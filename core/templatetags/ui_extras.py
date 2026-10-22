from django import template

register = template.Library()


@register.filter
def split(value, sep=','):
    """{{ "a,b"|split:"," }} -> ['a', 'b']"""
    return str(value).split(sep)


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def slashes(value):
    """Normalise a stored media path (Windows backslashes) for use in URLs."""
    return str(value or '').replace('\\', '/')
