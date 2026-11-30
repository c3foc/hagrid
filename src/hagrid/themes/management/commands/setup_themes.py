from pathlib import Path

from django.conf import settings
from django.core.management import BaseCommand

from hagrid.themes.models import Theme


class Command(BaseCommand):
    help = "Discover themes and set them up for selection in the web backend"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview changes without applying them.",
        )

    def _find_themes(self):
        # find the "themes" directory in the static files
        themes_dir = None
        for static_dir in settings.STATICFILES_DIRS:
            potential_themes_dir = Path(static_dir) / "themes"
            if potential_themes_dir.exists() and potential_themes_dir.is_dir():
                themes_dir = potential_themes_dir
                break
        # find every "theme.css" file
        theme_name_to_path = {}
        if themes_dir is None:
            self.stdout.write("No themes directory found.")
            return

        for theme_dir in themes_dir.iterdir():
            if theme_dir.is_dir():
                theme_css = theme_dir / "theme.css"
                if theme_css.exists():
                    # theme path should be the relative path under the static directory, e.g. "themes/40C3/theme.css"
                    theme_path = str(theme_css.relative_to(static_dir))
                    theme_name_to_path[theme_dir.name] = theme_path
        return theme_name_to_path

    def handle(self, *args, **options):
        theme_name_to_path = self._find_themes()
        for theme_name, theme_path in theme_name_to_path.items():
            self.stdout.write(f"Discovered theme: {theme_name} at '{theme_path}'")
            try:
                existing_theme = Theme.objects.get(name=theme_name)
                if existing_theme.path != theme_path:
                    self.stdout.write(
                        f"    Theme '{theme_name}' path has changed from '{existing_theme.path}' to '{theme_path}'."
                    )
                    if not options["dry_run"]:
                        existing_theme.path = theme_path
                        existing_theme.save()
                else:
                    self.stdout.write(
                        f"    Theme '{theme_name}' already exists with the same path."
                    )
            except Theme.DoesNotExist:
                self.stdout.write(f"    Theme '{theme_name}' is new and will be added.")
                if not options["dry_run"]:
                    Theme.objects.create(name=theme_name, path=theme_path)
