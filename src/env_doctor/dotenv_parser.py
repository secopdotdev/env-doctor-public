"""dotenv_parser — parse .env / .env.example files into key-name sets.

Values are NEVER returned or retained. The parse boundary enforces the
values-never-emitted security invariant architecturally.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
# Text up to and including a closing quote. A backslash escapes the quote inside
# double quotes only.
_CLOSING = {
    '"': re.compile(r'(?:\\.|[^"\\])*"'),
    "'": re.compile(r"[^']*'"),
    "`": re.compile(r"[^`]*`"),
}


class ParseError(ValueError):
    """A file that cannot be parsed. The message holds a line number only."""


def _closes(text: str, quote: str, lineno: int) -> bool:
    """Return True if *text* holds the closing *quote*.

    Raises:
        ParseError: something other than a comment follows the closing quote.
    """
    match = _CLOSING[quote].match(text)
    if match is None:
        return False
    rest = text[match.end() :].strip()
    if rest and not rest.startswith("#"):
        raise ParseError(f"text after closing quote at line {lineno}")
    return True


def parse_file(path: Path, *, strict: bool = False) -> frozenset[str]:
    """Return the set of key names in a file. See ``parse_lines``."""
    return frozenset(parse_lines(path, strict=strict))


def parse_lines(path: Path, *, strict: bool = False) -> dict[str, int]:
    """Parse a .env-style file and return each key name with its line number.

    Values are discarded at this boundary. In a malformed file a returned name
    can still be value text, so a caller must not print one without checking it.

    Args:
        path: Path to the .env file to parse.
        strict: Raise on a malformed line instead of skipping it. Used for
            ``.env.example``, where a skipped line could be a required key.
            A value that starts with ``=`` is also malformed then.

    Returns:
        Key name to line number (the last one, for a repeated key).

    Warnings emitted to stderr (never echoing line content or a key name):
        - ``warn: skipping malformed line N`` — no ``=`` delimiter or invalid key
        - ``warn: duplicate key at line N of FILE`` — key seen again (last wins)

    Raises:
        ParseError: a quoted value is never closed, text other than a comment
            follows a closing quote, a PEM block is not quoted, or (strict) a
            line is malformed. The message holds a line number only.
    """
    keys: dict[str, int] = {}
    open_quote = ""  # quote character of a value still open from an earlier line
    open_line = 0

    with path.open(encoding="utf-8-sig") as fh:
        for lineno, raw_line in enumerate(fh, start=1):
            # Strip CRLF / LF
            line = raw_line.rstrip("\r\n")

            # Lines inside a multi-line value are value text, never keys
            if open_quote:
                if _closes(line, open_quote, lineno):
                    open_quote = ""
                continue

            # Skip blank lines
            if not line.strip():
                continue

            # Skip full-line comments
            if line.lstrip().startswith("#"):
                continue

            # Strip optional `export ` prefix, tolerating leading whitespace
            # (e.g. an indented `  export FOO=bar` from a shell profile).
            stripped = line.lstrip()
            if stripped.startswith("export "):
                line = stripped[len("export "):]

            # Split on first `=` only; the value is inspected for where it ends,
            # then discarded
            key, separator, value = line.partition("=")
            value = value.lstrip()
            if separator and value.startswith(tuple(_CLOSING)):
                if not _closes(value[1:], value[0], lineno):
                    open_quote, open_line = value[0], lineno
            elif "-----BEGIN " in line and "-----END " not in line:
                # Its later lines would be read as keys
                raise ParseError(f"unquoted multi-line value starting at line {lineno}")

            key = key.strip()

            # Must be `KEY=...` with a plain key name; anything else may be
            # value text, so only its line NUMBER is ever emitted. In the
            # example, `NAME==` is taken for wrapped base64, not a key.
            wrapped = strict and value.startswith("=")
            if not separator or not _KEY.fullmatch(key) or wrapped:
                print(f"warn: skipping malformed line {lineno}", file=sys.stderr)
                if strict:
                    raise ParseError(f"malformed line {lineno}")
                continue

            if key in keys:
                print(
                    f"warn: duplicate key at line {lineno} of {path.name}",
                    file=sys.stderr,
                )

            keys[key] = lineno

    if open_quote:
        raise ParseError(f"unterminated quoted value starting at line {open_line}")

    return keys


def parse_process_env(canonical: frozenset[str]) -> frozenset[str]:
    """Return the subset of canonical keys that are set in the process environment.

    This implements MISSING-only mode for ``--target-env``: we compare only
    the keys the caller cares about (defined in ``.env.example``) against the
    live ``os.environ``. We never return the full process environment.

    Args:
        canonical: The key names from ``.env.example`` (the reference set).

    Returns:
        A frozenset of key names from ``canonical`` that are present in
        ``os.environ``. Keys absent from ``canonical`` are never returned,
        preventing ``os.environ`` from leaking system variables.
    """
    env_keys: frozenset[str] = frozenset(os.environ.keys())
    return canonical & env_keys
