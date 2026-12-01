from django.contrib import admin
from django.contrib.auth.models import Group

from accounts.models import User
from core.admin import ReadOnlyModelAdmin

# Roles live on User.role; Django groups are unused, and their default admin
# would be writable.
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(ReadOnlyModelAdmin):
    list_display = ("username", "email", "role", "is_active", "is_superuser")
    list_filter = ("role", "is_active", "is_superuser")
    search_fields = ("username", "email", "first_name", "last_name")
    exclude = ("password",)
