from django import template

from hagrid.staticpages.templating import render_content

register = template.Library()


@register.simple_tag(takes_context=True)
def render_static_page_content(context, static_page):
    return render_content(static_page, context)
