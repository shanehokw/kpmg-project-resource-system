"""Typed readers for settings that come from environment variables."""

import os

from django.core.exceptions import ImproperlyConfigured

TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off", ""})
LIST_SEPARATOR = ","


def read_env_str(name: str, default: str | None = None) -> str:
    """Return the variable's value, or `default`; raise if neither exists."""
    value = os.environ.get(name, default)
    if value is None:
        raise ImproperlyConfigured(f"Environment variable {name} is required.")
    return value


def read_env_bool(name: str, default: bool = False) -> bool:
    """Return the variable as a boolean, accepting 1/0, true/false, yes/no, on/off."""
    raw_value = os.environ.get(name)
    if raw_value is None:
        return default
    normalised = raw_value.strip().lower()
    if normalised in TRUE_VALUES:
        return True
    if normalised in FALSE_VALUES:
        return False
    raise ImproperlyConfigured(
        f"Environment variable {name} must be a boolean, got {raw_value!r}."
    )


def read_env_list(name: str, default: list[str] | None = None) -> list[str]:
    """Return a comma-separated variable as a list, ignoring blank items."""
    raw_value = os.environ.get(name)
    if raw_value is None:
        return list(default or [])
    return [item.strip() for item in raw_value.split(LIST_SEPARATOR) if item.strip()]
