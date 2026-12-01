"""Root URL configuration.

Django admin is mounted at /django-admin/ as a read-only operations tool for
superusers (ADR 0008); business administrators use the application's own views.
"""

from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("django-admin/", admin.site.urls),
]
