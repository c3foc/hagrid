from functools import lru_cache

from django import template
from django.contrib.staticfiles import finders

from hagrid.themes.models import Theme

register = template.Library()


@lru_cache
def _static_file_exists(path):
    return bool(finders.find(path))


@register.filter
def as_theme_static_path(path):
    active_theme = Theme.objects.filter(is_active=True).first()
    if not active_theme:
        return path
    # active_theme.path is the path to the theme's CSS file, relative to the static directory, e.g. 'themes/40C3/theme.css'.
    # we want to return the path to the theme's static files, which are located in the same directory as the CSS file.
    theme_path = active_theme.path.rsplit("/", 1)[0]  # get the directory of the CSS file
    result = f"{theme_path}/{path}"
    if not _static_file_exists(result):
        return path
    return result
