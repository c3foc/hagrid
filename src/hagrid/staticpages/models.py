import markdown
from django.db import models
from django.utils.safestring import mark_safe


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
    show_in_footer = models.BooleanField(default=False, db_index=True)
    show_in_header = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    @property
    def content_rendered(self):
        if self.content_mode == self.ContentMode.HTML:
            return mark_safe(self.content)
        return mark_safe(markdown.markdown(self.content))
