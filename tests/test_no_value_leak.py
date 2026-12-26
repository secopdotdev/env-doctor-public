"""No part of a value is printed, also when a file is malformed.

All values are made-up placeholders.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from env_doctor import cli

_HEAD = "QZJXQVKW"  # first line of a wrapped value
_UPPER = "ZKXQJVWZ"  # continuation line that looks like a variable name
_MIXED = "zqxJKV7wq"  # continuation line that does not


def _files(tmp_path: Path, example: str, env: str) -> tuple[Path, Path]:
    example_path = tmp_path / ".env.example"
    example_path.write_text(example, encoding="utf-8")
    env_path = tmp_path / ".env"
    env_path.write_text(env, encoding="utf-8")
    return example_path, env_path


def _run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "env_doctor", *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "A_KEY": "1"},
    )


def _assert_no_fragment(proc: subprocess.CompletedProcess[str]) -> None:
    output = (proc.stdout + proc.stderr).lower()
    for value in (_HEAD, _UPPER, _MIXED):
        for start in range(len(value) - 3):
            assert value[start : start + 4].lower() not in output


@pytest.mark.parametrize("continuation", [_UPPER, _MIXED])
def test_env_extra_is_given_by_line_number_in_text(
    tmp_path: Path, continuation: str
) -> None:
    example, env = _files(tmp_path, "A_KEY=\n", f"A_KEY={_HEAD}\n{continuation}==\n")

    proc = _run(example, env)

    assert proc.returncode == 0
    assert "EXTRA         line 2\n" in proc.stdout
    assert "0 missing, 1 extra" in proc.stdout
    _assert_no_fragment(proc)


@pytest.mark.parametrize("continuation", [_UPPER, _MIXED])
def test_env_extra_is_given_by_line_number_in_json(
    tmp_path: Path, continuation: str
) -> None:
    example, env = _files(tmp_path, "A_KEY=\n", f"A_KEY={_HEAD}\n{continuation}==\n")

    proc = _run(example, env, "--format", "json", "--strict")

    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["summary"] == {"missing": 0, "extra": 1}
    assert payload["findings"] == [
        {"key": None, "class": "EXTRA", "source": str(env), "line": 2}
    ]
    _assert_no_fragment(proc)


def test_env_duplicate_warning_gives_the_line_only(tmp_path: Path) -> None:
    example, env = _files(
        tmp_path, "A_KEY=\n", f"A_KEY={_HEAD}\n{_UPPER}==\n{_UPPER}==\n"
    )

    proc = _run(example, env)

    assert proc.returncode == 0
    assert "warn: duplicate key at line 3 of .env\n" in proc.stderr
    _assert_no_fragment(proc)


def test_env_extras_are_listed_in_file_order(tmp_path: Path) -> None:
    # Sorting by name would show how the hidden names compare
    example, env = _files(tmp_path, "A_KEY=\n", "A_KEY=1\nZZ=1\nAA=1\n")

    proc = _run(example, env, "--format", "json")

    assert [f["line"] for f in json.loads(proc.stdout)["findings"]] == [2, 3]


@pytest.mark.parametrize("fmt", ["text", "json"])
@pytest.mark.parametrize("target", [[], ["--target-env"]], ids=["file", "process"])
def test_unconventional_example_name_is_given_by_line(
    tmp_path: Path, fmt: str, target: list[str]
) -> None:
    example, env = _files(
        tmp_path, f"A_KEY=\n{_MIXED}=\nREQUIRED_X=\n{_MIXED}=\n", "A_KEY=1\n"
    )

    proc = _run(example, env, "--format", fmt, *target)

    assert proc.returncode == 1
    assert "warn: duplicate key at line 4 of .env.example\n" in proc.stderr
    assert "REQUIRED_X" in proc.stdout
    if fmt == "json":
        named, unnamed = json.loads(proc.stdout)["findings"]
        assert named["key"] == "REQUIRED_X"
        assert (unnamed["key"], unnamed["line"]) == (None, 4)
    else:
        assert "MISSING       line 4\n" in proc.stdout
    _assert_no_fragment(proc)


@pytest.mark.parametrize("target", [[], ["--target-env"]], ids=["file", "process"])
@pytest.mark.parametrize(
    "line", [f"{_UPPER}==", f"{_MIXED}==", f"{_UPPER}= ={_HEAD}"]
)
def test_example_value_starting_with_equals_exits_2(
    tmp_path: Path, line: str, target: list[str]
) -> None:
    example, env = _files(tmp_path, f"A_KEY=\n{line}\n", "A_KEY=1\n")

    proc = _run(example, env, *target)

    assert proc.returncode == 2
    assert "line 2" in proc.stderr
    assert proc.stdout == ""
    _assert_no_fragment(proc)


@pytest.mark.parametrize("fmt", ["text", "json"])
@pytest.mark.parametrize("bad", ["example", "env"])
def test_invalid_utf8_exits_2_with_a_fixed_message(
    tmp_path: Path, bad: str, fmt: str
) -> None:
    example, env = _files(tmp_path, "A_KEY=\n", "A_KEY=1\n")
    path = example if bad == "example" else env
    path.write_bytes(b"A_KEY=" + _HEAD.encode() + b"\xff\n")

    proc = _run(example, env, "--format", fmt)

    assert proc.returncode == 2
    assert proc.stderr == f"error: could not read {path}: not valid UTF-8\n"
    assert proc.stdout == ""


def test_unexpected_error_prints_no_message_or_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    example, env = _files(tmp_path, "A_KEY=\n", "A_KEY=1\n")

    def explode(*args: object, **kwargs: object) -> None:
        raise RuntimeError(_HEAD)

    monkeypatch.setattr(Path, "open", explode)
    monkeypatch.setattr(sys, "argv", ["env-doctor", str(example), str(env)])

    with pytest.raises(SystemExit) as exit_info:
        cli.main()

    assert exit_info.value.code == 2
    captured = capsys.readouterr()
    assert captured.err == "error: internal failure (RuntimeError)\n"
    assert captured.out == ""


def test_bad_argument_prints_no_file_text(tmp_path: Path) -> None:
    example, env = _files(tmp_path, "A_KEY=\n", f"A_KEY={_HEAD}\n{_UPPER}==\n")

    proc = _run(example, env, "--format", "yaml")

    assert proc.returncode == 2
    _assert_no_fragment(proc)
