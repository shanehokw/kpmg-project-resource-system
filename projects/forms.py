"""Forms for the project pages. Parsing only; the rules live in the services."""

from django import forms

from accounts.models import User, UserRole
from accounts.selectors import list_active_users_with_role
from projects.models import (
    CLIENT_NAME_MAX_LENGTH,
    PROJECT_CODE_MAX_LENGTH,
    PROJECT_NAME_MAX_LENGTH,
    Project,
)

DATE_WIDGET = forms.DateInput(attrs={"type": "date"})


class UserChoiceField(forms.ModelChoiceField):
    """A user picker that shows full names where they exist."""

    def label_from_instance(self, user: User) -> str:
        return user.get_full_name() or user.username


class ProjectForm(forms.Form):
    """Project fields an Administrator edits. The code is set once, on create."""

    name = forms.CharField(max_length=PROJECT_NAME_MAX_LENGTH)
    client = forms.CharField(max_length=CLIENT_NAME_MAX_LENGTH)
    manager = UserChoiceField(queryset=None, label="Project Manager")
    start_date = forms.DateField(widget=DATE_WIDGET)
    end_date = forms.DateField(
        required=False, widget=DATE_WIDGET, help_text="Leave blank if open-ended."
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        label="Active",
        help_text="An inactive project accepts no new assignments or timesheets.",
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["manager"].queryset = list_active_users_with_role(role=UserRole.PM)


class NewProjectForm(ProjectForm):
    code = forms.CharField(
        max_length=PROJECT_CODE_MAX_LENGTH,
        help_text="A short unique code. It cannot be changed later.",
    )
    field_order = ["code", "name", "client", "manager", "start_date", "end_date"]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # New projects start active; deactivating is an edit.
        del self.fields["is_active"]


def build_project_initial(project: Project) -> dict:
    return {
        "name": project.name,
        "client": project.client,
        "manager": project.manager,
        "start_date": project.start_date,
        "end_date": project.end_date,
        "is_active": project.is_active,
    }


class AssignmentForm(forms.Form):
    consultant = UserChoiceField(queryset=None)
    start_date = forms.DateField(widget=DATE_WIDGET)
    end_date = forms.DateField(
        required=False, widget=DATE_WIDGET, help_text="Leave blank if open-ended."
    )

    def __init__(self, *args, project: Project, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # One assignment per consultant and project (docs/ASSUMPTIONS.md, L13).
        self.fields["consultant"].queryset = list_active_users_with_role(
            role=UserRole.CONSULTANT
        ).exclude(assignments__project=project)
        self.fields["start_date"].initial = project.start_date
        self.fields["end_date"].initial = project.end_date


class EndAssignmentForm(forms.Form):
    end_date = forms.DateField(widget=DATE_WIDGET)
