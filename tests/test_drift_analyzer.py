"""Tests for drift_analyzer.

Pure function tests: no I/O, no fixtures required. All tests run in < 1ms.
"""

from __future__ import annotations

from env_doctor.drift_analyzer import DriftReport, Finding, analyze


def _analyze(
    canonical: frozenset[str],
    actual: frozenset[str],
    *,
    target_env_mode: bool = False,
) -> DriftReport:
    return analyze(
        canonical,
        actual,
        example_path=".env.example",
        env_path=".env",
        target_env_mode=target_env_mode,
    )


def test_clean() -> None:
    report = _analyze(frozenset({"A", "B"}), frozenset({"A", "B"}))
    assert report.missing == ()
    assert report.extra == ()


def test_missing_one() -> None:
    report = _analyze(frozenset({"A", "B"}), frozenset({"A"}))
    assert len(report.missing) == 1
    assert report.missing[0].key == "B"
    assert report.missing[0].drift_class == "MISSING"
    assert report.missing[0].source == ".env.example"
    assert report.extra == ()


def test_missing_multiple() -> None:
    report = _analyze(frozenset({"A", "B", "C"}), frozenset())
    assert len(report.missing) == 3
    keys = {f.key for f in report.missing}
    assert keys == {"A", "B", "C"}
    for finding in report.missing:
        assert finding.drift_class == "MISSING"


def test_extra_one() -> None:
    report = analyze(
        frozenset({"A"}),
        frozenset({"A", "OLD_KEY"}),
        example_path=".env.example",
        env_path=".env",
        target_env_mode=False,
        env_lines={"A": 1, "OLD_KEY": 2},
    )
    assert report.missing == ()
    assert len(report.extra) == 1
    assert report.extra[0].key is None
    assert report.extra[0].line == 2
    assert report.extra[0].drift_class == "EXTRA"
    assert report.extra[0].source == ".env"


def test_both_classes() -> None:
    report = _analyze(frozenset({"A", "B"}), frozenset({"A", "EXTRA_KEY"}))
    assert len(report.missing) == 1
    assert report.missing[0].key == "B"
    assert len(report.extra) == 1
    assert report.extra[0].key is None


def test_target_env_mode_suppresses_extra() -> None:
    # Even with extra keys in actual, target_env_mode produces empty extra
    report = _analyze(
        frozenset({"A"}),
        frozenset({"A", "PATH", "HOME", "TERM"}),
        target_env_mode=True,
    )
    assert report.extra == ()
    assert report.missing == ()


def test_findings_sorted() -> None:
    report = _analyze(frozenset({"ZEBRA", "ALPHA", "MIDDLE"}), frozenset())
    keys = [f.key or "" for f in report.missing]
    assert keys == sorted(keys)


def test_no_values_in_report() -> None:
    """Type-level assertion: Finding has no value field; DriftReport has none either.

    pyright strict mode enforces this — if value were added, strict typing
    would require it everywhere and this test suite would fail to type-check.
    """
    f = Finding(key="DB_PASSWORD", drift_class="MISSING", source=".env.example")
    assert not hasattr(f, "value")
    report = _analyze(frozenset({"DB_PASSWORD"}), frozenset())
    assert report.missing[0].key == "DB_PASSWORD"
    assert not hasattr(report.missing[0], "value")


def test_report_metadata() -> None:
    report = analyze(
        frozenset({"A"}),
        frozenset(),
        example_path="/path/.env.example",
        env_path="/path/.env",
        target_env_mode=False,
    )
    assert report.example_path == "/path/.env.example"
    assert report.env_path == "/path/.env"
    assert report.target_env_mode is False


def test_target_env_mode_flag_stored() -> None:
    report = _analyze(frozenset({"A"}), frozenset({"A"}), target_env_mode=True)
    assert report.target_env_mode is True
