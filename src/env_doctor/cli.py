"""cli — env-doctor entry point.

Wires dotenv_parser, drift_analyzer, and reporter together.
Exit codes: 0=clean, 1=drift found, 2=tool error (file not found, bad args).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from env_doctor.dotenv_parser import ParseError, parse_lines, parse_process_env
from env_doctor.drift_analyzer import analyze
from env_doctor.reporter import format_json, format_text


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="env-doctor",
        description="Mechanical CI/pre-commit gate for .env drift detection.",
    )
    parser.add_argument(
        "example_path",
        nargs="?",
        default=".env.example",
        metavar="EXAMPLE_PATH",
        help="Path to the canonical .env.example file (default: .env.example)",
    )
    parser.add_argument(
        "env_path",
        nargs="?",
        default=".env",
        metavar="ENV_PATH",
        help=(
            "Path to the .env file to check (default: .env);"
            " ignored with --target-env"
        ),
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        default=False,
        help="Exit 1 on EXTRA (undocumented) keys in addition to MISSING keys",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        dest="output_format",
        help="Output format: text (default) or json",
    )
    parser.add_argument(
        "--target-env",
        action="store_true",
        default=False,
        help="Audit live process environment instead of ENV_PATH; EXTRA is suppressed",
    )
    return parser


def _read(path: Path, *, strict: bool = False) -> dict[str, int]:
    """Parse *path*, or exit 2 with a message that holds no file content."""
    try:
        return parse_lines(path, strict=strict)
    except UnicodeDecodeError:
        # The exception text quotes a byte of the file
        reason = "not valid UTF-8"
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
    except ParseError as exc:
        reason = str(exc)
    print(f"error: could not read {path}: {reason}", file=sys.stderr)
    sys.exit(2)


def main() -> None:
    """Entry point for env-doctor CLI."""
    parser = _build_parser()
    args = parser.parse_args()

    try:
        code = _check(args)
    except Exception as exc:
        # No message and no traceback: either could hold file content
        print(f"error: internal failure ({type(exc).__name__})", file=sys.stderr)
        sys.exit(2)
    sys.exit(code)


def _check(args: argparse.Namespace) -> int:
    """Run the check, print the report and return the exit code."""
    example_path = Path(args.example_path).resolve()
    env_path = Path(args.env_path).resolve()

    # Validate example file exists
    if not example_path.is_file():
        print(
            f"error: .env.example not found at {example_path}",
            file=sys.stderr,
        )
        sys.exit(2)

    # Validate env file exists (unless --target-env)
    if not args.target_env and not env_path.is_file():
        print(
            f"error: .env not found at {env_path}",
            file=sys.stderr,
        )
        sys.exit(2)

    # Parse canonical key set from example file. An unreadable, non-UTF-8 or
    # unparseable file is a TOOL error (exit 2), not drift (exit 1) -- this lets
    # CI distinguish "the gate itself failed" from "the project has drift".
    example_lines = _read(example_path, strict=True)
    canonical = frozenset(example_lines)

    # Parse actual key set from .env file or live process environment
    env_lines: dict[str, int] = {}
    if args.target_env:
        actual = parse_process_env(canonical)
        env_label = "<process env>"
    else:
        env_lines = _read(env_path)
        actual = frozenset(env_lines)
        env_label = str(env_path)

    # Analyze drift
    report = analyze(
        canonical,
        actual,
        example_path=str(example_path),
        env_path=env_label,
        target_env_mode=args.target_env,
        example_lines=example_lines,
        env_lines=env_lines,
    )

    # Format and emit output
    if args.output_format == "json":
        print(format_json(report))
    else:
        print(format_text(report))

    # Determine exit code
    # Exit 1 if: any MISSING, OR any EXTRA under --strict
    has_missing = len(report.missing) > 0
    has_extra = len(report.extra) > 0
    if has_missing or (args.strict and has_extra):
        return 1
    return 0
