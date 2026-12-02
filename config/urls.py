"""Root URL configuration.

Django admin is mounted at /django-admin/ as a read-only operations tool for
superusers (ADR 0008); business administrators use the application's own views.
"""

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from accounts.views import show_api_token
from core.views import show_home

# Django's own views, with templates in templates/registration/. Password reset
# by email is left out: the system sends no email (docs/ASSUMPTIONS.md).
account_patterns = [
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "password/",
        auth_views.PasswordChangeView.as_view(),
        name="password_change",
    ),
    path(
        "password/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    path("api-token/", show_api_token, name="api_token"),
]

urlpatterns = [
    path("", show_home, name="home"),
    path("accounts/", include(account_patterns)),
    path("users/", include("accounts.urls")),
    path("projects/", include("projects.urls")),
    path("timesheets/", include("timesheets.urls")),
    path("api/v1/", include("api.urls")),
    path("django-admin/", admin.site.urls),
]
