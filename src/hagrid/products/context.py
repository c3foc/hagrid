from django.conf import settings

from hagrid.products.models import StoreSettings


def contextprocessor(request):
    return {
        "store_settings": StoreSettings.objects.first(),
        "HAGRID_VERSION": settings.HAGRID_VERSION,
    }
