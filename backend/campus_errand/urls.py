"""Root URL configuration.

Every API route lives under /api/ and is declared in errand/urls.py, so this file
stays stable while the 20 endpoints (F01-F34) evolve.
"""

from django.urls import include, path

urlpatterns = [
    path('api/', include('errand.urls')),
]
