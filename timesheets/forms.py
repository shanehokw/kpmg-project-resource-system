"""Forms for the timesheet pages. Parsing only; the rules live in the services."""

import datetime

from django import forms
from django.core.exceptions import ValidationError

from core.exceptions import DomainError
from core.views import add_error_to_form
from projects.models import ProjectQuerySet
from timesheets.durations import (
    FORMAT_HINT,
    InvalidDurationError,
    format_duration,
    parse_duration,
    validate_entry_minutes,
)
from timesheets.models import ENTRY_NOTE_MAX_LENGTH, TimesheetEntry, TimesheetStatus
from timesheets.services import EntryInput
from timesheets.weeks import get_current_week_start, get_week_start, list_week_days

# Long enough for any sensible Duration ("1d 7h 59m"), short enough that the
# parser never sees very long input.
DURATION_TEXT_MAX_LENGTH = 32
DURATION_FIELD_PREFIX = "duration_"
NOTE_FIELD_PREFIX = "note_"
MESSAGE_TOO_LONG = "Use at most {max_length} characters."
MESSAGE_NOTE_WITHOUT_DURATION = "Add a duration for this day, or clear the note."
REJECTION_REASON_ROWS = 3
DURATION_HELP_TEXT = (
    f"Enter each day's time with units, {FORMAT_HINT}. "
    "Leave a day blank if you did not work on this project."
)


class DurationTextField(forms.CharField):
    """A Duration typed as text, such as `4h30m`, cleaned to whole minutes."""

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("max_length", DURATION_TEXT_MAX_LENGTH)
        super().__init__(**kwargs)

    def to_python(self, value) -> int | None:
        text = super().to_python(value)
        if not text:
            return None
        if len(text) > self.max_length:
            raise ValidationError(
                MESSAGE_TOO_LONG.format(max_length=self.max_length), code="max_length"
            )
        try:
            minutes = parse_duration(text)
            validate_entry_minutes(minutes)
        except InvalidDurationError as error:
            raise ValidationError(error.message) from error
        return minutes

    def run_validators(self, value) -> None:
        # The length limit applies to the text and is checked in to_python;
        # CharField's own validators would wrongly run on the parsed minutes.
        return None


class WeekChoiceForm(forms.Form):
    """Step one of recording time: which project and which week."""

    project = forms.ModelChoiceField(queryset=None, empty_label=None)
    week = forms.DateField(
        label="Any day in the week",
        widget=forms.DateInput(attrs={"type": "date"}),
        help_text="The timesheet covers Monday to Sunday of this week.",
    )

    def __init__(self, *args, projects: ProjectQuerySet, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = projects
        self.fields["week"].initial = get_current_week_start()

    def clean_week(self) -> datetime.date:
        return get_week_start(self.cleaned_data["week"])


class WeekEntriesForm(forms.Form):
    """The weekly grid: one Duration and one note for each day, Monday first.

    A blank day has no entry. The services check every business rule again.
    """

    def __init__(self, *args, week_start: datetime.date, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.week_days = list_week_days(week_start)
        for index, day in enumerate(self.week_days):
            self.fields[f"{DURATION_FIELD_PREFIX}{index}"] = DurationTextField(
                required=False,
                label=day.strftime("%a %d %b"),
                widget=forms.TextInput(
                    attrs={"placeholder": "e.g. 8h", "data-duration": "true"}
                ),
            )
            self.fields[f"{NOTE_FIELD_PREFIX}{index}"] = forms.CharField(
                required=False,
                max_length=ENTRY_NOTE_MAX_LENGTH,
                label=f"Note for {day:%a %d %b}",
            )

    def clean(self) -> dict:
        cleaned_data = super().clean()
        for index in range(len(self.week_days)):
            duration_name = f"{DURATION_FIELD_PREFIX}{index}"
            has_note = bool(cleaned_data.get(f"{NOTE_FIELD_PREFIX}{index}"))
            has_duration = cleaned_data.get(duration_name) is not None
            if has_note and not has_duration and duration_name not in self.errors:
                self.add_error(duration_name, MESSAGE_NOTE_WITHOUT_DURATION)
        return cleaned_data

    def list_day_rows(
        self,
    ) -> list[tuple[datetime.date, forms.BoundField, forms.BoundField]]:
        """Each day with its duration and note fields, for the template."""
        return [
            (
                day,
                self[f"{DURATION_FIELD_PREFIX}{index}"],
                self[f"{NOTE_FIELD_PREFIX}{index}"],
            )
            for index, day in enumerate(self.week_days)
        ]

    def add_service_error(self, error: DomainError) -> None:
        """Show a service error on the day it is about, or above the grid."""
        day = error.details.get("date")
        for index, week_day in enumerate(self.week_days):
            if day == week_day.isoformat():
                self.add_error(f"{DURATION_FIELD_PREFIX}{index}", error.message)
                return
        add_error_to_form(self, error)

    def list_entries(self) -> list[EntryInput]:
        """The filled-in days as service input. Call after `is_valid()`."""
        entries = []
        for index, day in enumerate(self.week_days):
            minutes = self.cleaned_data.get(f"{DURATION_FIELD_PREFIX}{index}")
            if minutes is not None:
                note = self.cleaned_data.get(f"{NOTE_FIELD_PREFIX}{index}", "")
                entries.append(EntryInput(date=day, minutes=minutes, note=note))
        return entries


def build_initial_entries(
    entries: list[TimesheetEntry], week_start: datetime.date
) -> dict[str, str]:
    """Grid values for a saved timesheet, so editing starts from what is stored."""
    index_by_day = {day: index for index, day in enumerate(list_week_days(week_start))}
    initial = {}
    for entry in entries:
        index = index_by_day[entry.date]
        initial[f"{DURATION_FIELD_PREFIX}{index}"] = format_duration(
            entry.duration_minutes
        )
        initial[f"{NOTE_FIELD_PREFIX}{index}"] = entry.note
    return initial


class RejectionForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"rows": REJECTION_REASON_ROWS}),
        help_text="The consultant sees this reason.",
    )


class ProjectTimesheetFilterForm(forms.Form):
    """Filters on a project's timesheet list. Both are optional."""

    status = forms.ChoiceField(
        required=False, choices=[("", "Any status"), *TimesheetStatus.choices]
    )
    week = forms.DateField(
        required=False,
        label="Week containing",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def clean_week(self) -> datetime.date | None:
        day = self.cleaned_data["week"]
        return get_week_start(day) if day else None
