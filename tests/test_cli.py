"""Tests for CLI — subprocess integration tests.

These tests invoke the real entry point via subprocess and verify the
exit-code contract that CI and pre-commit hooks rely on.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"
PARSER_FIXTURES = FIXTURES / "parser"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    """Run env-doctor as a subprocess and return the completed process."""
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "env_doctor", *args],
        capture_output=True,
        text=True,
    )


def test_clean_exits_0() -> None:
    result = run_cli(
        str(FIXTURES / "clean" / ".env.example"),
        str(FIXTURES / "clean" / ".env"),
    )
    assert result.returncode == 0


def test_missing_exits_1() -> None:
    result = run_cli(
        str(FIXTURES / "missing_one" / ".env.example"),
        str(FIXTURES / "missing_one" / ".env"),
    )
    assert result.returncode == 1


def test_missing_key_in_output() -> None:
    result = run_cli(
        str(FIXTURES / "missing_one" / ".env.example"),
        str(FIXTURES / "missing_one" / ".env"),
    )
    assert "KEY2" in result.stdout
    assert "MISSING" in result.stdout


def test_extra_default_exits_0() -> None:
    """EXTRA is warn-only in default mode — exit 0."""
    result = run_cli(
        str(FIXTURES / "extra_one" / ".env.example"),
        str(FIXTURES / "extra_one" / ".env"),
    )
    assert result.returncode == 0


def test_extra_strict_exits_1() -> None:
    """EXTRA exits 1 under --strict."""
    result = run_cli(
        str(FIXTURES / "extra_one" / ".env.example"),
        str(FIXTURES / "extra_one" / ".env"),
        "--strict",
    )
    assert result.returncode == 1


def test_json_format_valid() -> None:
    result = run_cli(
        str(FIXTURES / "both_classes" / ".env.example"),
        str(FIXTURES / "both_classes" / ".env"),
        "--format",
        "json",
    )
    parsed = json.loads(result.stdout)
    assert parsed["schema_version"] == "1"


def test_missing_example_file_exits_2() -> None:
    result = run_cli(
        str(FIXTURES / "nonexistent" / ".env.example"),
        str(FIXTURES / "clean" / ".env"),
    )
    assert result.returncode == 2


def test_missing_env_file_exits_2() -> None:
    result = run_cli(
        str(FIXTURES / "clean" / ".env.example"),
        str(FIXTURES / "nonexistent" / ".env"),
    )
    assert result.returncode == 2


def test_target_env_mode_e2e(tmp_path: Path) -> None:
    """--target-env audits the live process env (MISSING-only) and marks the JSON.

    Closes the CLI-wiring coverage gap: env_label '<process env>', target_env_mode
    True, the absent canonical key is MISSING, and EXTRA (the rest of os.environ)
    is suppressed in target-env mode.
    """
    example = tmp_path / ".env.example"
    example.write_text(
        "ENVDOCTOR_E2E_PRESENT=x\nENVDOCTOR_E2E_ABSENT=y\n", encoding="utf-8"
    )
    env = dict(os.environ)
    env["ENVDOCTOR_E2E_PRESENT"] = "set"
    env.pop("ENVDOCTOR_E2E_ABSENT", None)
    argv = [
        sys.executable, "-m", "env_doctor",
        str(example), "--target-env", "--format", "json",
    ]
    result = subprocess.run(argv, capture_output=True, text=True, env=env)  # noqa: S603
    # ENVDOCTOR_E2E_ABSENT is in the example but missing from the process env → exit 1
    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["target_env_mode"] is True
    assert payload["env_path"] == "<process env>"
    finding_keys = [f["key"] for f in payload["findings"]]
    assert "ENVDOCTOR_E2E_ABSENT" in finding_keys
    assert "ENVDOCTOR_E2E_PRESENT" not in finding_keys  # satisfied → not a finding
    # EXTRA is suppressed in target-env mode: no os.environ noise leaks in
    assert payload["summary"]["extra"] == 0


def test_undecodable_env_file_exits_2(tmp_path: Path) -> None:
    """A non-UTF-8 .env is a TOOL error (exit 2), not drift (exit 1).

    A permission/encoding failure must not masquerade as a drift finding, which
    would make CI report 'drift' when the gate itself could not read the file.
    """
    example = tmp_path / ".env.example"
    example.write_text("FOO=bar\n", encoding="utf-8")
    bad = tmp_path / ".env"
    bad.write_bytes(b"FOO=bar\n\x89\xff\xfe invalid utf-8\n")
    result = run_cli(str(example), str(bad))
    assert result.returncode == 2
    assert "could not read" in result.stderr


def test_e2e_values_never_printed() -> None:
    """End-to-end: secret values must never appear in stdout or stderr.

    Uses a fixture where one key (DB_PASSWORD) is absent from the env side,
    forcing a real MISSING finding to be generated and printed. Asserts that
    the secret values from both .env.example and .env never leak into stdout
    or stderr.
    """
    result = run_cli(
        str(FIXTURES / "secret_missing" / ".env.example"),
        str(FIXTURES / "secret_missing" / ".env"),
    )
    # Expect exit 1 because DB_PASSWORD is MISSING
    assert result.returncode == 1
    # Secrets from .env.example (implicitly parsed) and .env must never appear
    assert "CHANGE_ME" not in result.stdout
    assert "CHANGE_ME" not in result.stderr
    assert "changeme" not in result.stdout
    assert "changeme" not in result.stderr
