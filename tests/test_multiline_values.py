"""Text from a multi-line value must never be reported as a key.

All values are placeholders; PEM markers are assembled at run time.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from env_doctor.dotenv_parser import parse_file

_BEGIN = "-----BEGIN " + "PRIVATE KEY-----"
_END = "-----END " + "PRIVATE KEY-----"


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("quote", ['"', "'", "`"])
def test_quoted_multiline_value_yields_no_keys(tmp_path: Path, quote: str) -> None:
    block = f"{_BEGIN}\nVALUELINEONE\n\n# x\nVALUELINETWO==\n{_END}"
    path = _write(tmp_path, f"BLOCK={quote}{block}{quote}\nNEXT=1\n")

    assert parse_file(path) == frozenset({"BLOCK", "NEXT"})


def test_escaped_quote_does_not_close_the_value(tmp_path: Path) -> None:
    path = _write(tmp_path, 'FIRST="a \\"b\nVALUELINETWO==\n"\nNEXT=1\n')

    assert parse_file(path) == frozenset({"FIRST", "NEXT"})


def test_invalid_key_is_reported_by_line_number_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(tmp_path, "GOOD=1\nVALUE+LINE/TWO==\n")

    assert parse_file(path) == frozenset({"GOOD"})
    err = capsys.readouterr().err
    assert "line 2" in err
    assert "VALUE" not in err


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "env_doctor", *args],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("text", "lineno"),
    [
        ("A=\n2FA_KEY=\n", 2),
        ("A=\nVALUELINE\n", 2),
        ("A='VALUELINE\nREQ=\nC='x'\n", 3),
        ('A="VALUELINE"VALUEREST\n', 1),
    ],
    ids=["digit-key", "no-delimiter", "stray-apostrophe", "text-after-quote"],
)
def test_unparseable_example_line_exits_2(
    tmp_path: Path, text: str, lineno: int
) -> None:
    env = _write(tmp_path, "A=1\nC=1\n")
    example = tmp_path / ".env.example"
    example.write_text(text, encoding="utf-8")

    for args in ([str(example), str(env)], [str(example), "--target-env"]):
        proc = _run(*args)

        assert proc.returncode == 2
        assert f"line {lineno}" in proc.stderr
        assert "VALUE" not in proc.stdout + proc.stderr


@pytest.mark.parametrize("quote", ['"', "'", "`"])
def test_text_after_closing_quote_in_env_exits_2(tmp_path: Path, quote: str) -> None:
    env = _write(tmp_path, f"A={quote}VALUELINE\nVALUE{quote}VALUEREST\n")
    example = tmp_path / ".env.example"
    example.write_text("A=\n", encoding="utf-8")

    proc = _run(str(example), str(env))

    assert proc.returncode == 2
    assert "line 2" in proc.stderr
    assert "VALUE" not in proc.stdout + proc.stderr


def test_comment_after_closing_quote_is_accepted(tmp_path: Path) -> None:
    path = _write(tmp_path, 'A="x\\"y" # note\nB=\'x\'#note\nC=`x\ny`  \nD=1\n')

    assert parse_file(path) == frozenset({"A", "B", "C", "D"})


@pytest.mark.parametrize(
    "text",
    [
        'FIRST=1\nBLOCK="VALUELINEONE\nVALUELINETWO==\n',
        f"FIRST=1\nBLOCK={_BEGIN}\nVALUELINETWO==\n{_END}\n",
        f"FIRST=1\n{_BEGIN}\nVALUELINETWO==\n{_END}\n",
    ],
    ids=["unclosed-quote", "unquoted-block", "bare-block"],
)
def test_unparseable_value_exits_2_without_content(tmp_path: Path, text: str) -> None:
    env = _write(tmp_path, text)
    example = tmp_path / ".env.example"
    example.write_text("FIRST=\n", encoding="utf-8")

    for paths in ([example, env], [env, example]):
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "env_doctor", *map(str, paths)],
            capture_output=True,
            text=True,
            check=False,
        )

        assert proc.returncode == 2
        assert "line 2" in proc.stderr
        assert "VALUELINE" not in proc.stdout + proc.stderr
