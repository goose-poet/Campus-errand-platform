"""App configuration for the errand app."""

from django.apps import AppConfig


class ErrandConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'errand'
    verbose_name = 'Campus errand'
