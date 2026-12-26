"""drift_analyzer — compare key sets and classify drift.

Pure functions with zero I/O. The data model contains no values, and no name
read from the env file: in a malformed file a "key name" can be part of a value.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

# The only names that may be printed, and only when read from the example file
_PRINTABLE = re.compile(r"[A-Z_][A-Z0-9_]*")


@dataclass(frozen=True)
class Finding:
    """A single drift finding. ``key`` is None when the name must not be printed."""

    key: str | None
    drift_class: str  # "MISSING" | "EXTRA"
    source: str  # which file/source the key appeared in
    line: int | None = None  # line of the key in that file


@dataclass(frozen=True)
class DriftReport:
    """The result of comparing canonical and actual key sets.

    All fields are printable names, line numbers or metadata.
    """

    example_path: str
    env_path: str
    target_env_mode: bool
    missing: tuple[Finding, ...]
    extra: tuple[Finding, ...]


def analyze(
    canonical: frozenset[str],
    actual: frozenset[str],
    *,
    example_path: str,
    env_path: str,
    target_env_mode: bool,
    example_lines: Mapping[str, int] | None = None,
    env_lines: Mapping[str, int] | None = None,
) -> DriftReport:
    """Compare canonical key set against actual key set and produce a DriftReport.

    Args:
        canonical: Key names from ``.env.example`` (the authoritative shape).
        actual: Key names from ``.env`` or process env (what is actually set).
        example_path: String representation of the example file path (for report).
        env_path: String representation of the env file / source (for report).
        target_env_mode: When True, EXTRA findings are suppressed (process env
            contains system vars that are not project configuration).
        example_lines: Line number of each key in the example file.
        env_lines: Line number of each key in the env file.

    Returns:
        A frozen ``DriftReport``. An EXTRA finding never has a name, and a
        MISSING one only if it looks like a conventional variable name. Named
        findings are sorted by name, the others by line: sorting hidden names
        would show how they compare.
    """
    example_lines = example_lines or {}
    env_lines = env_lines or {}
    missing_keys = canonical - actual
    extra_keys = frozenset[str]() if target_env_mode else (actual - canonical)

    missing_findings = tuple(
        sorted(
            (
                Finding(
                    key=k if _PRINTABLE.fullmatch(k) else None,
                    drift_class="MISSING",
                    source=example_path,
                    line=example_lines.get(k),
                )
                for k in missing_keys
            ),
            key=lambda f: (f.key is None, f.key or "", f.line or 0),
        )
    )

    extra_findings = tuple(
        sorted(
            (
                Finding(
                    key=None,
                    drift_class="EXTRA",
                    source=env_path,
                    line=env_lines.get(k),
                )
                for k in extra_keys
            ),
            key=lambda f: f.line or 0,
        )
    )

    return DriftReport(
        example_path=example_path,
        env_path=env_path,
        target_env_mode=target_env_mode,
        missing=missing_findings,
        extra=extra_findings,
    )
