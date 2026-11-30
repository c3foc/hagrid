from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import StaticPage


@admin.register(StaticPage)
class PriceAdmin(admin.ModelAdmin):
    list_display = [
        "slug",
        "title",
        "view_page",
        "show_navbar",
        "show_footer",
        "show_title",
        "show_in_footer",
        "show_in_header",
    ]
    list_editable = ["show_navbar", "show_footer", "show_title", "show_in_footer", "show_in_header"]
    list_filter = []

    @admin.display(description="View page")
    def view_page(self, obj):
        return format_html('<a href="{}">View</a>', reverse("staticpages", args=[obj.slug]))
