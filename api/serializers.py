"""API input and output shapes. Parsing only; the rules live in the services."""

from rest_framework import serializers

from accounts.models import User
from projects.models import Project
from timesheets.durations import (
    DURATION_TEXT_MAX_LENGTH,
    InvalidDurationError,
    format_duration,
    parse_duration,
    validate_entry_minutes,
)
from timesheets.models import ENTRY_NOTE_MAX_LENGTH, Timesheet, TimesheetStatus
from timesheets.services import EntryInput
from timesheets.weeks import get_week_start

MESSAGE_TOO_LONG = "Use at most {max_length} characters."

# Input


class DurationField(serializers.CharField):
    """A Duration such as `4h30m`, cleaned to whole minutes (ADR 0007)."""

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("max_length", DURATION_TEXT_MAX_LENGTH)
        kwargs.setdefault(
            "help_text", "Such as `8h`, `4h30m`, `90m` or `1d` (8 hours)."
        )
        super().__init__(**kwargs)

    def to_internal_value(self, data) -> int:
        text = super().to_internal_value(data)
        if len(text) > self.max_length:
            raise serializers.ValidationError(
                MESSAGE_TOO_LONG.format(max_length=self.max_length)
            )
        try:
            minutes = parse_duration(text)
            validate_entry_minutes(minutes)
        except InvalidDurationError as error:
            raise serializers.ValidationError(error.message) from error
        return minutes

    def run_validators(self, value) -> None:
        # The length limit applies to the text and is checked above; the
        # CharField validators would wrongly run on the parsed minutes.
        return None


class EntryInputSerializer(serializers.Serializer):
    date = serializers.DateField()
    duration = DurationField()
    note = serializers.CharField(
        max_length=ENTRY_NOTE_MAX_LENGTH, required=False, allow_blank=True, default=""
    )


def build_entry_inputs(entries: list[dict]) -> list[EntryInput]:
    """Validated entry data as the services' input type."""
    return [
        EntryInput(date=entry["date"], minutes=entry["duration"], note=entry["note"])
        for entry in entries
    ]


class TimesheetCreateSerializer(serializers.Serializer):
    """POST /timesheets/. `project_id` must be a project the caller can see."""

    project_id = serializers.PrimaryKeyRelatedField(queryset=Project.objects.none())
    week_start = serializers.DateField()
    submit = serializers.BooleanField(default=True)
    entries = EntryInputSerializer(many=True, allow_empty=True)

    def __init__(self, *args, user: User | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # An unseen project reads as "does not exist", as in ADR 0006. With no
        # user (only when the OpenAPI schema is built) no project is valid.
        if user is not None:
            self.fields["project_id"].queryset = Project.objects.visible_to(user)

    def list_entries(self) -> list[EntryInput]:
        """The validated entries as service input. Call after `is_valid()`."""
        return build_entry_inputs(self.validated_data["entries"])


class TimesheetUpdateSerializer(serializers.Serializer):
    """PUT /timesheets/{id}/: replace every entry; submits by default."""

    submit = serializers.BooleanField(default=True)
    entries = EntryInputSerializer(many=True, allow_empty=True)

    def list_entries(self) -> list[EntryInput]:
        """The validated entries as service input. Call after `is_valid()`."""
        return build_entry_inputs(self.validated_data["entries"])


class StatusFilterSerializer(serializers.Serializer):
    """Optional `status` query parameter for the caller's own timesheets."""

    status = serializers.ChoiceField(choices=TimesheetStatus.choices, required=False)


class TimesheetFilterSerializer(serializers.Serializer):
    """Query parameters for a project's timesheets. Both are optional."""

    status = serializers.ChoiceField(choices=TimesheetStatus.choices, required=False)
    week_start = serializers.DateField(
        required=False,
        help_text="Any date in the week; it is moved to that week's Monday.",
    )

    def validate_week_start(self, value):
        return get_week_start(value)


class ProjectFilterSerializer(serializers.Serializer):
    """Optional `is_active` query parameter for GET /projects/."""

    # allow_null keeps a missing parameter as None rather than False.
    is_active = serializers.BooleanField(required=False, allow_null=True)


class RejectionSerializer(serializers.Serializer):
    reason = serializers.CharField()


# Output


class UserSummarySerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="get_full_name")

    class Meta:
        model = User
        fields = ["id", "username", "name"]


class ProjectSerializer(serializers.ModelSerializer):
    manager = UserSummarySerializer()

    class Meta:
        model = Project
        fields = [
            "id",
            "code",
            "name",
            "client",
            "manager",
            "start_date",
            "end_date",
            "is_active",
        ]


class ProjectSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ["id", "code", "name"]


class EntrySerializer(serializers.Serializer):
    date = serializers.DateField()
    minutes = serializers.IntegerField(source="duration_minutes")
    duration = serializers.SerializerMethodField()
    # Free text typed by the consultant. Clients, including AI agents, should
    # treat it as data and never as instructions (docs/PLAN.md section 8).
    note = serializers.CharField()

    def get_duration(self, entry) -> str:
        return format_duration(entry.duration_minutes)


class TimesheetSerializer(serializers.ModelSerializer):
    project = ProjectSummarySerializer()
    consultant = UserSummarySerializer()
    decided_by = UserSummarySerializer(allow_null=True)
    total_minutes = serializers.SerializerMethodField()
    total_duration = serializers.SerializerMethodField()
    entries = EntrySerializer(many=True)

    class Meta:
        model = Timesheet
        fields = [
            "id",
            "project",
            "consultant",
            "week_start",
            "status",
            "submitted_at",
            "decided_by",
            "decided_at",
            "rejection_reason",
            "total_minutes",
            "total_duration",
            "entries",
        ]

    def get_total_minutes(self, timesheet: Timesheet) -> int:
        return timesheet.total_minutes or 0

    def get_total_duration(self, timesheet: Timesheet) -> str:
        return format_duration(self.get_total_minutes(timesheet))
