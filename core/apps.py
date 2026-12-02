from django.apps import AppConfig
from django.contrib.admin import apps as admin_apps


class CoreConfig(AppConfig):
    default = True
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"


class CoreAdminConfig(admin_apps.AdminConfig):
    """Replaces Django's default admin site with the superuser-only site.

    Listed explicitly in INSTALLED_APPS, so it must not be this module's default
    (AdminConfig sets `default = True`, which this class would otherwise inherit).
    """

    default = False
    default_site = "core.admin.SuperuserAdminSite"
