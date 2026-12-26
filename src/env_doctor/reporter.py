"""reporter — format DriftReport as human-readable text or JSON.

INVARIANT: Neither format function accepts values as input, and DriftReport
holds no name read from the env file. A finding without a name is given by line.
"""

from __future__ import annotations

import json

from env_doctor.drift_analyzer import DriftReport


def format_text(report: DriftReport) -> str:
    """Format a DriftReport as a human-readable text table.

    Output is width-aligned and color-free (suitable for pipes and CI logs).
    Values are never emitted — see the module invariant.

    Args:
        report: The drift report to format.

    Returns:
        A multi-line string with one row per finding and a summary line.
    """
    lines: list[str] = []

    if not report.missing and not report.extra:
        lines.append("env-doctor: clean — no drift detected")
    else:
        lines.append(
            f"env-doctor: comparing {report.example_path} vs {report.env_path}"
        )
        lines.append("")

        col_width = 12
        for finding in (*report.missing, *report.extra):
            name = finding.key or f"line {finding.line}"
            lines.append(f"{finding.drift_class:<{col_width}}  {name}")

    n_missing = len(report.missing)
    n_extra = len(report.extra)
    lines.append(f"\n{n_missing} missing, {n_extra} extra")
    return "\n".join(lines)


def format_json(report: DriftReport) -> str:
    """Format a DriftReport as a JSON string per the v1 schema.

    Schema version: "1". No values are emitted. A finding whose name may not be
    printed has ``"key": null`` and a ``"line"`` number.

    Args:
        report: The drift report to format.

    Returns:
        A JSON string conforming to the schema.
    """
    findings: list[dict[str, str | int | None]] = []
    for finding in (*report.missing, *report.extra):
        entry: dict[str, str | int | None] = {
            "key": finding.key,
            "class": finding.drift_class,
            "source": finding.source,
        }
        if finding.key is None:
            entry["line"] = finding.line
        findings.append(entry)

    payload: dict[str, object] = {
        "schema_version": "1",
        "example_path": report.example_path,
        "env_path": report.env_path,
        "target_env_mode": report.target_env_mode,
        "summary": {
            "missing": len(report.missing),
            "extra": len(report.extra),
        },
        "findings": findings,
    }
    return json.dumps(payload, indent=2)
