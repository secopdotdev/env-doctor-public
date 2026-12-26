"""Tests for reporter.

Security gate tests are written first (test-first per TDD methodology).
The `test_malformed_line_warning_no_leak` test uses subprocess and requires
the CLI.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from env_doctor.dotenv_parser import parse_file
from env_doctor.drift_analyzer import analyze

FIXTURES = Path(__file__).parent / "fixtures" / "parser"


def _make_report(
    *,
    canonical_keys: frozenset[str] | None = None,
    actual_keys: frozenset[str] | None = None,
    env_lines: dict[str, int] | None = None,
) -> object:
    default_keys: frozenset[str] = frozenset({"KEY1", "KEY2"})
    canonical = canonical_keys if canonical_keys is not None else default_keys
    actual = actual_keys if actual_keys is not None else default_keys
    return analyze(
        canonical,
        actual,
        example_path=".env.example",
        env_path=".env",
        target_env_mode=False,
        env_lines=env_lines,
    )


def test_text_missing_present() -> None:
    from env_doctor.reporter import format_text

    report = _make_report(
        canonical_keys=frozenset({"KEY1", "KEY2"}),
        actual_keys=frozenset({"KEY1"}),
    )
    output = format_text(report)  # type: ignore[arg-type]
    assert "KEY2" in output
    assert "MISSING" in output


def test_text_extra_present() -> None:
    from env_doctor.reporter import format_text

    report = _make_report(
        canonical_keys=frozenset({"KEY1"}),
        actual_keys=frozenset({"KEY1", "OLD_KEY"}),
        env_lines={"KEY1": 1, "OLD_KEY": 2},
    )
    output = format_text(report)  # type: ignore[arg-type]
    assert "OLD_KEY" not in output
    assert "EXTRA         line 2" in output


def test_json_schema() -> None:
    from env_doctor.reporter import format_json

    report = _make_report(
        canonical_keys=frozenset({"KEY1", "KEY2"}),
        actual_keys=frozenset({"KEY1"}),
    )
    output = format_json(report)  # type: ignore[arg-type]
    parsed = json.loads(output)
    # Required top-level fields
    assert "schema_version" in parsed
    assert parsed["schema_version"] == "1"
    assert "example_path" in parsed
    assert "env_path" in parsed
    assert "target_env_mode" in parsed
    assert "summary" in parsed
    assert "findings" in parsed
    # findings structure
    for finding in parsed["findings"]:
        assert "key" in finding
        assert "class" in finding
        assert "source" in finding


def test_json_missing_count() -> None:
    from env_doctor.reporter import format_json

    report = _make_report(
        canonical_keys=frozenset({"A", "B", "C"}),
        actual_keys=frozenset(),
    )
    output = format_json(report)  # type: ignore[arg-type]
    parsed = json.loads(output)
    assert parsed["summary"]["missing"] == 3


def test_values_never_in_text_output() -> None:
    """Security gate: secret values must never appear in text output."""
    from env_doctor.reporter import format_text

    # Parse the secret_values fixture to get canonical keys
    canonical = parse_file(FIXTURES / "secret_values.env")
    # Actual set has one key removed (DB_PASSWORD is missing)
    actual = canonical - frozenset({"DB_PASSWORD"})
    report = analyze(
        canonical,
        actual,
        example_path=".env.example",
        env_path=".env",
        target_env_mode=False,
    )
    output = format_text(report)
    # Values must not appear
    assert "CHANGE_ME" not in output
    assert "changeme" not in output
    # Key name must be present
    assert "DB_PASSWORD" in output


def test_values_never_in_json_output() -> None:
    """Security gate: secret values must never appear in JSON output."""
    from env_doctor.reporter import format_json

    canonical = parse_file(FIXTURES / "secret_values.env")
    actual = canonical - frozenset({"DB_PASSWORD"})
    report = analyze(
        canonical,
        actual,
        example_path=".env.example",
        env_path=".env",
        target_env_mode=False,
    )
    output = format_json(report)
    # Values must not appear
    assert "CHANGE_ME" not in output
    assert "changeme" not in output
    # Key name must be in findings
    parsed = json.loads(output)
    finding_keys = [f["key"] for f in parsed["findings"]]
    assert "DB_PASSWORD" in finding_keys


def test_malformed_line_warning_no_leak() -> None:
    """Security gate: malformed-line warning must not leak secret values to stderr.

    This test is the primary guard for the values-never-emitted rule — it tests
    the actual emission path (the parser stderr warning) that carries leak risk.

    Requires the CLI to be wired up.
    """
    fixture = FIXTURES / "malformed_secret.env"
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "env_doctor", str(fixture), str(fixture)],
        capture_output=True,
        text=True,
    )
    stdout = result.stdout
    stderr = result.stderr
    # Secret value must not appear in either stream
    assert "CHANGE_ME" not in stdout, f"Value leaked to stdout: {stdout!r}"
    assert "CHANGE_ME" not in stderr, f"Value leaked to stderr: {stderr!r}"
    # Warning must be present in stderr
    assert "warn: skipping malformed line 1" in stderr
