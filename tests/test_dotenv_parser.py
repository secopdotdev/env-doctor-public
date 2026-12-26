"""Tests for dotenv_parser.

All tests are hermetic: they use fixture files under tests/fixtures/parser/
and do not touch the real process environment.
"""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "parser"


def parse(filename: str) -> frozenset[str]:
    """Helper: import lazily to keep error messages local to each test."""
    from env_doctor.dotenv_parser import parse_file

    return parse_file(FIXTURES / filename)


def test_standard() -> None:
    result = parse("standard.env")
    assert result == frozenset({"KEY1", "KEY2"})


def test_export_prefix() -> None:
    result = parse("export_prefix.env")
    assert result == frozenset({"KEY1", "KEY2"})


def test_export_prefix_indented() -> None:
    """An indented `  export KEY=v` yields KEY, not the literal 'export KEY'."""
    result = parse("export_indented.env")
    assert result == frozenset({"INDENTED_KEY", "NORMAL_KEY"})
    # Regression guard: the literal 'export' must never survive as part of a key
    assert not any("export" in k for k in result)


def test_double_quotes() -> None:
    result = parse("double_quotes.env")
    assert result == frozenset({"KEY1", "KEY2"})


def test_single_quotes() -> None:
    result = parse("single_quotes.env")
    assert result == frozenset({"KEY1", "KEY2"})


def test_equals_in_value() -> None:
    result = parse("equals_in_value.env")
    # split on first = only: KEY1=a=b=c → key=KEY1, value=a=b=c
    assert result == frozenset({"KEY1", "KEY2"})
    assert "b" not in result
    assert "a" not in result


def test_comments() -> None:
    result = parse("comments.env")
    assert result == frozenset({"KEY1", "KEY2"})
    # comment line not extracted as a key
    for k in result:
        assert not k.startswith("#")


def test_blank_value() -> None:
    # KEY1= (blank value) → key IS present
    result = parse("blank_value.env")
    assert result == frozenset({"KEY1", "KEY2"})


def test_blank_lines() -> None:
    result = parse("blank_lines.env")
    assert result == frozenset({"KEY1", "KEY2"})


def test_crlf() -> None:
    result = parse("crlf.env")
    assert result == frozenset({"KEY1", "KEY2"})


def test_duplicate_keys(capsys: pytest.CaptureFixture[str]) -> None:
    result = parse("duplicate_keys.env")
    # last occurrence wins; only one unique key name
    assert result == frozenset({"KEY1"})
    captured = capsys.readouterr()
    assert "duplicate" in captured.err.lower() or "warn" in captured.err.lower()


def test_secret_values_not_in_return() -> None:
    result = parse("secret_values.env")
    # keys extracted correctly
    assert result == frozenset({"DB_PASSWORD", "API_KEY"})
    # values must not appear in the frozenset
    assert "CHANGE_ME" not in result
    assert "changeme" not in result


def test_malformed_secret_key_not_extracted() -> None:
    # DB_PASSWORD: CHANGE_ME — colon delimiter, no = → malformed, skip
    result = parse("malformed_secret.env")
    assert result == frozenset()
    assert "DB_PASSWORD" not in result


def test_malformed_secret_warning_omits_line_content(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Security gate: warning for malformed line must NOT echo line content."""
    parse("malformed_secret.env")
    captured = capsys.readouterr()
    stderr = captured.err
    # Warning must be present
    assert "warn: skipping malformed line 1" in stderr
    # Value must NOT appear in warning
    assert "CHANGE_ME" not in stderr


def test_parse_process_env_filters_to_canonical(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """parse_process_env returns only canonical keys present in the env (hermetic)."""
    from env_doctor.dotenv_parser import parse_process_env

    # Hermetic + platform-deterministic: control the env rather than reading PATH
    # (whose casing varies on Windows). Use a present key and an absent key.
    monkeypatch.setenv("ENVDOCTOR_PRESENT_KEY", "x")
    monkeypatch.delenv("ENVDOCTOR_ABSENT_KEY", raising=False)
    canonical: frozenset[str] = frozenset(
        {"ENVDOCTOR_PRESENT_KEY", "ENVDOCTOR_ABSENT_KEY"}
    )
    result = parse_process_env(canonical)
    assert result == frozenset({"ENVDOCTOR_PRESENT_KEY"})
    assert result <= canonical


def test_blank_key_treated_as_malformed(capsys: pytest.CaptureFixture[str]) -> None:
    """Lines like `=value` (no key before =) are malformed — skipped with warning."""
    result = parse("blank_key.env")
    # Only KEY1 extracted; blank-key line is skipped
    assert result == frozenset({"KEY1"})
    captured = capsys.readouterr()
    assert "warn: skipping malformed line 1" in captured.err
