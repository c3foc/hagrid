from hagrid.themes.models import Theme


def context_processor(request):
    return {
        "active_themes": Theme.objects.filter(is_active=True),
    }
