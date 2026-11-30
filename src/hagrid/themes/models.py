from django.db import models


class Theme(models.Model):
    name = models.CharField(max_length=100, unique=True)
    path = models.CharField(
        max_length=250,
        help_text="Path to the theme's CSS file, relative to the static directory, e.g. 'themes/40C3/theme.css'.",
    )
    is_active = models.BooleanField(default=False)

    def __str__(self):
        return self.name
