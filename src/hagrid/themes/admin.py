from io import StringIO

from django.contrib import admin, messages
from django.core.management import call_command
from django.http import HttpResponseRedirect
from django.urls import path, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_POST

from .models import Theme


@admin.register(Theme)
class ThemeAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active", "path"]
    list_editable = ["is_active"]
    list_filter = ["is_active"]
    change_list_template = "admin/themes/theme/change_list.html"

    def get_urls(self):
        return [
            path(
                "setup-themes/",
                self.admin_site.admin_view(require_POST(self.setup_themes)),
                name="themes_theme_setup",
            ),
            *super().get_urls(),
        ]

    def setup_themes(self, request):
        output = StringIO()
        call_command("setup_themes", stdout=output)
        self.message_user(
            request,
            format_html("Themes set up successfully.<pre>{}</pre>", output.getvalue()),
            messages.SUCCESS,
        )
        return HttpResponseRedirect(reverse("admin:themes_theme_changelist"))
