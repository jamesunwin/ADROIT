"""The external-drivers audit (2026-11-30): SModelS's largest finite ratio whatever its predictions' order, a ratio
given but not a number kept as an unfinished comparison (ED-01), and the driver's own reason for a failure (ED-04)."""
from __future__ import annotations

import itertools
import json
import math
from types import SimpleNamespace

import pytest

from adroit.constraints import lhc, smodels_driver as driver
from adroit.parameter_space import searches
from adroit.parameter_space.classes import Point

NAN, INF = math.nan, math.inf


def _row(r):
    """A results row as ``describe_prediction`` writes it for an observed ratio ``r``."""
    finite = r is not None and math.isfinite(r)
    row = {"analysis": f"A{r}", "r_obs": r if finite else None, "r_exp": None, "txnames": ["T"], "dataset": "d"}
    if r is not None and not finite:
        row["r_obs_not_finite"] = True
    return row


VALUES = [0.5, NAN, 2.0, None, INF]


@pytest.mark.parametrize("order", list(itertools.permutations(VALUES)))
def test_the_largest_finite_ratio_is_found_whatever_the_order(order) -> None:
    """ED-01 (high): sorted by the raw value, a NaN left the order undefined, and the first finite row was taken: 0.5,
    NaN, 2.0 reported r_max = 0.5, not excluded. In every order of these five, the table's order puts 2.0 first and the
    summary takes it, excludes, and counts the two ratios that are not numbers."""
    summary = driver._summarise([_row(r) for r in order], {"r_threshold": 1.0})
    assert summary["r_max"] == 2.0 and summary["excluded"] is True and summary["analysis"] == "A2.0"
    assert summary.get("not_finite_results") == 2


@pytest.mark.parametrize("order", list(itertools.permutations(VALUES)))
def test_the_results_table_puts_the_largest_finite_ratio_first(order) -> None:
    """ED-01: the table's own order, finite ratios first, largest first."""
    predictions = [SimpleNamespace(getRValue=lambda *a, r=r: r) for r in order]
    assert sorted(predictions, key=driver._ratio_order, reverse=True)[0].getRValue() == 2.0


def test_none_and_all_invalid_stay_without_a_result() -> None:
    """ED-01's controls: no ratio at all, or none finite, is no r_max, never an exclusion or an allowance."""
    for rows in ([], [_row(None)], [_row(NAN), _row(INF)]):
        summary = driver._summarise(rows, {"r_threshold": 1.0})
        assert summary["r_max"] is None and summary["excluded"] is False


def _search(monkeypatch, result):
    monkeypatch.setattr(searches, "lhc_spectrum", lambda *args: ("spectrum", 0.1))
    return searches.lhc_search(None, Point(m_chi=10, m_med=20), True,
                               {"status": "ok", "analysis": "ATLAS-test", "coverage_sigmacut_fb": 0.,
                                "coverage": {}, **result})


def test_a_finite_exclusion_stands_beside_a_ratio_that_is_not_a_number(monkeypatch) -> None:
    outcome = _search(monkeypatch, {"r_max": 2.0, "not_finite_results": 1})
    assert outcome.excluded is True and outcome.ratio == 2.0


def test_a_ratio_that_is_not_a_number_leaves_a_non_excluding_result_unresolved(monkeypatch) -> None:
    """ED-01: the finite ratios do not exclude, but one comparison did not complete: unresolved, not allowed."""
    outcome = _search(monkeypatch, {"r_max": 0.5, "not_finite_results": 1})
    assert outcome.excluded is None and outcome.value == 0.5 and "not a number" in outcome.why
    assert _search(monkeypatch, {"r_max": 0.5}).excluded is False            # every comparison completed: allowed


@pytest.mark.parametrize("stdout, stderr, words", [
    (json.dumps({"status": "error", "error": "RuntimeError: the database cannot be read"}), "",
     "RuntimeError: the database cannot be read"),
    ("", "Traceback: ImportError: smodels", "Traceback: ImportError: smodels"),
    (json.dumps({"status": "error", "error": "the database cannot be read"}), "a warning",
     "the database cannot be read | a warning"),
    ("{not json", "", "the SModelS driver exited with status 1 and gave no reason")])
def test_a_failed_driver_s_reason_reaches_the_caller(monkeypatch, stdout, stderr, words) -> None:
    """ED-04 (medium): the caller read stderr alone, and the driver's structured reason on stdout was lost
    (RuntimeError('')). Its reason, with stderr as context, or what is known where neither says, is raised."""
    monkeypatch.setattr(lhc.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout=stdout,
                                                                                 stderr=stderr))
    lhc._RESULTS.clear()
    with pytest.raises(RuntimeError) as raised:
        lhc.run(["a spectrum"])
    assert str(raised.value) == words
    lhc._RESULTS.clear()
