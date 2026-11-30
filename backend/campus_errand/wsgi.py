"""WSGI entry point for the Campus Errand Platform."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_errand.settings')

application = get_wsgi_application()
