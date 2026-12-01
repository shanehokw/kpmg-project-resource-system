import pytest
from django.core.exceptions import ImproperlyConfigured

from config.env import read_env_bool, read_env_list, read_env_str

VARIABLE_NAME = "TIMESHEETS_TEST_VARIABLE"


def test_read_env_str_missing_required_variable_raises(monkeypatch):
    monkeypatch.delenv(VARIABLE_NAME, raising=False)

    with pytest.raises(ImproperlyConfigured, match=VARIABLE_NAME):
        read_env_str(VARIABLE_NAME)


def test_read_env_str_missing_variable_returns_default(monkeypatch):
    monkeypatch.delenv(VARIABLE_NAME, raising=False)

    assert read_env_str(VARIABLE_NAME, default="fallback") == "fallback"


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [("true", True), ("ON", True), ("1", True), ("no", False), ("0", False)],
)
def test_read_env_bool_accepted_words_parse(monkeypatch, raw_value, expected):
    monkeypatch.setenv(VARIABLE_NAME, raw_value)

    assert read_env_bool(VARIABLE_NAME) is expected


def test_read_env_bool_unknown_word_raises(monkeypatch):
    monkeypatch.setenv(VARIABLE_NAME, "maybe")

    with pytest.raises(ImproperlyConfigured, match="must be a boolean"):
        read_env_bool(VARIABLE_NAME)


def test_read_env_list_splits_and_drops_blanks(monkeypatch):
    monkeypatch.setenv(VARIABLE_NAME, " localhost, ,127.0.0.1 ")

    assert read_env_list(VARIABLE_NAME) == ["localhost", "127.0.0.1"]
