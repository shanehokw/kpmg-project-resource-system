"""Template filters that render form widgets with Bootstrap 5 classes."""

from django import template
from django.forms import BoundField

register = template.Library()

CHECKBOX_CLASS = "form-check-input"
SELECT_CLASS = "form-select"
INPUT_CLASS = "form-control"
INVALID_CLASS = "is-invalid"
SELECT_WIDGET_TYPES = frozenset({"select", "selectmultiple"})


@register.filter
def render_bootstrap_widget(field: BoundField) -> str:
    """Render the field's widget with the Bootstrap class for its type."""
    if field.widget_type == "checkbox":
        css_class = CHECKBOX_CLASS
    elif field.widget_type in SELECT_WIDGET_TYPES:
        css_class = SELECT_CLASS
    else:
        css_class = INPUT_CLASS
    if field.errors:
        css_class = f"{css_class} {INVALID_CLASS}"
    existing_class = field.field.widget.attrs.get("class", "")
    return field.as_widget(attrs={"class": f"{css_class} {existing_class}".strip()})
