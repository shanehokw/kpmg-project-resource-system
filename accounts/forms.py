"""Forms for the user-management pages. Parsing only; the rules live in the services."""

from django import forms
from django.contrib.auth.forms import SetPasswordMixin

from accounts.models import User, UserRole
from accounts.services import has_role_dependencies

# The services report password problems on "password"; show them under the
# confirmation box, below both password fields.
PASSWORD_FIELD_NAMES = {"password": "password2"}
ROLE_LOCKED_HELP_TEXT = (
    "Locked: the role can only change while the user has no managed projects, "
    "assignments or timesheets, and never for your own account or a superuser."
)


class UserDetailsForm(forms.Form):
    first_name = forms.CharField(
        max_length=User._meta.get_field("first_name").max_length, required=False
    )
    last_name = forms.CharField(
        max_length=User._meta.get_field("last_name").max_length, required=False
    )
    email = forms.EmailField(required=False)
    role = forms.ChoiceField(choices=UserRole.choices)


class NewUserForm(SetPasswordMixin, UserDetailsForm):
    """Create a user with a first password. Django checks the two match."""

    username = forms.CharField(max_length=User._meta.get_field("username").max_length)
    password1, password2 = SetPasswordMixin.create_password_fields()
    field_order = ["username", "first_name", "last_name", "email", "role"]
    service_field_names = PASSWORD_FIELD_NAMES

    def clean(self) -> dict:
        self.validate_passwords()
        return super().clean()


class EditUserForm(UserDetailsForm):
    def __init__(self, *args, user: User, actor: User, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        is_role_locked = (
            user.pk == actor.pk or user.is_superuser or has_role_dependencies(user)
        )
        if is_role_locked:
            # Disabled fields keep their initial value, so the role is not sent.
            self.fields["role"].disabled = True
            self.fields["role"].help_text = ROLE_LOCKED_HELP_TEXT


class PasswordForm(SetPasswordMixin, forms.Form):
    password1, password2 = SetPasswordMixin.create_password_fields(
        label1="New password", label2="New password confirmation"
    )
    service_field_names = PASSWORD_FIELD_NAMES

    def clean(self) -> dict:
        self.validate_passwords()
        return super().clean()
