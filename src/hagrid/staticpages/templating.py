import re
from collections import defaultdict
from collections.abc import Mapping

from django.dispatch import Signal
from django.utils.safestring import mark_safe

template_variables = Signal()

_PLACEHOLDER_PATTERN = re.compile(r"{{\s*([A-Za-z0-9_]+)\s*}}")


def get_template_variables(static_page=None):
    """Return unique placeholder names and their callbacks from signal receivers."""
    from .models import StaticPage

    callbacks_by_name = defaultdict(list)
    for _, variables in template_variables.send(
        sender=StaticPage,
        static_page=static_page,
    ):
        if not isinstance(variables, Mapping):
            raise TypeError("Template variable receivers must return a mapping.")
        for name, callback in variables.items():
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_]+", name):
                raise ValueError(f"Invalid template variable name: {name!r}")
            if not callable(callback):
                raise TypeError(f"Template variable {name!r} must have a callable provider.")
            callbacks_by_name[name].append(callback)

    return {
        # Only add a callback if there's exactly one provider, so duplicate names don't cause ambiguity.
        name: callbacks[0]
        for name, callbacks in callbacks_by_name.items()
        if len(callbacks) == 1
    }


def render_content(static_page, context=None):
    """Render page markup, then substitute available placeholders used by the page."""
    if static_page.content_mode == static_page.ContentMode.MARKDOWN:
        import markdown

        content = markdown.markdown(static_page.content)
    else:
        content = static_page.content

    placeholder_names = dict.fromkeys(_PLACEHOLDER_PATTERN.findall(content))
    if not placeholder_names:
        return mark_safe(content)

    callbacks = get_template_variables(static_page)
    rendered_variables = {}
    for name in placeholder_names:
        if name in callbacks:
            rendered_value = callbacks[name](static_page, context)
            if not isinstance(rendered_value, str):
                raise TypeError(f"Template variable {name!r} must render to a string.")
            rendered_variables[name] = rendered_value

    # group(1) is the placeholder name; group(0) is its full syntax, used to preserve
    # placeholders that have no unique provider.
    content = _PLACEHOLDER_PATTERN.sub(
        lambda match: rendered_variables.get(match.group(1), match.group(0)),
        content,
    )
    return mark_safe(content)
