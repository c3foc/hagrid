from django.db import models


class StaticPage(models.Model):
    class ContentMode(models.TextChoices):
        MARKDOWN = "markdown", "Markdown"
        HTML = "html", "HTML"

    slug = models.SlugField(max_length=200, db_index=True, unique=True)
    title = models.CharField(max_length=200)
    content = models.TextField(default="", blank=True)
    content_mode = models.CharField(
        max_length=10,
        choices=ContentMode.choices,
        default=ContentMode.MARKDOWN,
    )
    show_navbar = models.BooleanField(default=True)
    show_footer = models.BooleanField(default=True)
    show_title = models.BooleanField(default=True)
    auto_scroll_speed = models.PositiveIntegerField(
        default=0,
        help_text="Automatic scroll speed in pixels per second. Set to 0 to disable.",
    )
    show_in_footer = models.BooleanField(default=False, db_index=True)
    show_in_header = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    @property
    def content_rendered(self):
        """Render content without template context; use the template tag to pass context."""
        from .templating import render_content

        return render_content(self)
