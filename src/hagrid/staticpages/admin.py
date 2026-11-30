from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import StaticPage
from .templating import get_template_variables


@admin.register(StaticPage)
class PriceAdmin(admin.ModelAdmin):
    list_display = [
        "slug",
        "title",
        "view_page",
        "show_navbar",
        "show_footer",
        "show_title",
        "auto_scroll_speed",
        "show_in_footer",
        "show_in_header",
    ]
    list_editable = [
        "show_navbar",
        "show_footer",
        "show_title",
        "auto_scroll_speed",
        "show_in_footer",
        "show_in_header",
    ]
    list_filter = []

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "content":
            variables = get_template_variables()
            available = ", ".join(f"{{{{ {name} }}}}" for name in sorted(variables)) or "none"
            formfield.help_text = format_html(
                "{}<br>Available template variables: {}",
                formfield.help_text or "",
                available,
            )
        return formfield

    @admin.display(description="View page")
    def view_page(self, obj):
        return format_html('<a href="{}">View</a>', reverse("staticpages", args=[obj.slug]))
