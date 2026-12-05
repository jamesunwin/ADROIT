"""OB-09 (1.0.2, 2026-11-30): the Constrain-a-model and Signal-best-fits reports open with "In brief", plain sentences
read from the result, as Explain a signal's does; every report closes with the terms it uses, defined. The detailed
text below is unchanged."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from adroit.core.glossary import GLOSSARY
from adroit.orchestrator import plain_summary
from adroit.parameter_space.classes import Point
from adroit.parameter_space.verdict import Crossing, Verdict


def _track1(crossings, unresolved=(), level="pending"):
    request = SimpleNamespace(x=SimpleNamespace(parameter="m_chi"), y=SimpleNamespace(parameter="g_chi"))
    verdict = Verdict(level=level, summary="a summary", target=0.12, crossings=list(crossings),
                      unresolved=list(unresolved))
    return SimpleNamespace(unsupported="", verdict=verdict, scan=SimpleNamespace(request=request))


def _c(status, excluded_by=(), pending=(), kind="contour"):
    return Crossing(point=Point(m_chi=100.0, m_med=1000.0, g_chi=0.1), status=status, excluded_by=list(excluded_by),
                    pending=list(pending), kind=kind, converged=kind == "contour",
                    **({"omega_h2": 0.13, "target": 0.12} if kind == "theory_band" else {}))


def test_constrain_a_model_opens_with_the_counts_its_verdict_holds() -> None:
    result = _track1([_c("excluded", ["direct detection"]), _c("excluded", ["direct detection", "colliders (CMS)"]),
                      _c("pending", pending=["gamma rays (Fermi-LAT dwarfs): awaiting its record"]), _c("viable")],
                     unresolved=["a contour's end not found"])
    text = "\n".join(plain_summary.track1(result))
    assert text.startswith("## In brief") and "on the plane scanned (m_chi against g_chi)" in text
    assert "at 4 refined points on the plane: 1 allowed by every applicable search, 2 excluded, 1 undecided" in text
    assert "direct detection (2 of 4 points), colliders (CMS) (1 of 4 points)" in text
    assert "gamma rays (Fermi-LAT dwarfs) (1 of 4 points)" in text and "1 item on whether" in text


def test_constrain_a_model_with_no_thermal_point_says_so_and_an_unsupported_one_has_none() -> None:
    text = "\n".join(plain_summary.track1(_track1([], level="overabundant")))
    assert "No refined point with the observed relic density was found on the plane scanned" in text
    assert plain_summary.track1(SimpleNamespace(unsupported="not computed")) == []


def test_terms_used_lists_only_the_terms_a_report_uses_defined() -> None:
    text = "The global significance is 3σ; the NR reference fit, its μ and ΔAIC."
    lines = plain_summary.terms(text)
    assert lines[1] == "## Terms used"
    named = {line.split("**")[1] for line in lines[3:]}
    assert named == {"global significance", "NR reference", "μ", "ΔAIC"}
    assert all(f"- **{k}**: {GLOSSARY[k]}." in lines for k in named)
    assert plain_summary.terms("nothing defined here") == []


def test_the_workbench_glossary_is_the_reports_glossary() -> None:
    from adroit.ui.style import GLOSSARY as shown
    assert shown is GLOSSARY and "Ωh²" in shown and "NR reference" in shown



# --- the auditor's owner-items audit (2026-12-01): OI-04 to OI-07 ----------------------------------------------------------

def test_theory_band_points_are_counted_apart_from_relic_solutions() -> None:
    """OI-06: an unrooted theory-band point (Ωh² = 0.13 against 0.12) had been counted as a point with the observed
    relic density. Band-only and mixed verdicts say each as the headline does."""
    band_only = "\n".join(plain_summary.track1(_track1([_c("viable", kind="theory_band")])))
    assert "No refined point with the observed relic density" in band_only
    assert "1 further grid point lies within the relic density's theory band, unrooted" in band_only
    mixed = "\n".join(plain_summary.track1(_track1([_c("excluded", ["direct detection"]),
                                                    _c("pending", pending=["halo: x"], kind="theory_band")])))
    assert "at 1 refined point on the plane: 0 allowed by every applicable search, 1 excluded, 0 undecided" in mixed
    assert "theory band, unrooted (not refined to the observed value): 0 allowed" in mixed


def test_a_kind_of_reason_is_counted_once_per_point() -> None:
    """OI-07: one point with two halo reasons had read "halo (2 of 1)"."""
    text = "\n".join(plain_summary.track1(_track1([_c("pending", pending=["halo: first", "halo: second"])])))
    assert "halo (1 of 1 point)" in text


def _signal(entries, combos=(), search=None, scan=None, z=1.28, p=0.1):
    from adroit.inference.dm_tournament import TournamentResult
    tournament = TournamentResult(ranking=list(entries), indistinguishable=[e.label for e in entries[:2]],
                                  classes_in_top_set=[], signal_fit_leader=entries[0].label, null_rank=2)
    return SimpleNamespace(global_p_closed_form=None, global_z=z, global_p_toys=p, global_toys=1000,
                           global_p_interval=[p * 0.9, p * 1.1], fits=[1, 2], max_local_z=2.5, tournament=tournament,
                           combinations=list(combos), candidate_failures={}, agent_search=search, halo_scan=scan)


def _entry(label, coverage="complete"):
    from adroit.inference.dm_tournament import Entry
    return Entry(label=label, z_signal=2.0, z_joint=1.8, chi2_pg=0.5, p_pg=0.48, aic=1.0, null_coverage=coverage)


def test_the_opening_states_the_widest_scope_s_significance_first() -> None:
    """OI-04: with an agent-led search, the opening had given the fixed scan's 1.28σ as corrected for every candidate
    tried; the detailed text's 0.42σ came after. The widest scope's comes first, the fixed scan's labelled."""
    search = SimpleNamespace(global_z=0.42, global_p_toys=0.34, global_toys=1000, global_p_interval=[0.31, 0.37])
    text = "\n".join(plain_summary.signal(_signal([_entry("A"), _entry("B")], search=search)))
    first = text.split("**The excess.**")[1]
    assert first.index("0.42σ") < first.index("1.28σ") and "the agent-led search's variants included" in first
    assert "Over the fixed scan's own 2 candidates alone" in first


@pytest.mark.parametrize("coverage, limits, left, deaf, says", [
    ("complete", {"DEAP": 3.0}, {}, {}, "null searches compared (DEAP) has p = 0.48"),
    ("partial", {"DEAP": 3.0}, {"PICO": "no record"}, {}, "; left out: PICO"),
    ("complete", {}, {}, {"PICO": "insensitive"}, "None of the null searches constrains it (PICO cannot)"),
    ("none", {}, {"PICO": "no record"}, {}, "not established: none could be compared (PICO)"),
    ("not_requested", {}, {}, {}, "No null search was requested")])
def test_agreement_with_the_null_searches_is_said_only_where_they_were_compared(coverage, limits, left, deaf,
                                                                                 says) -> None:
    """OI-05: a p = 1 placeholder had been reported as agreement with null searches never compared."""
    combo = SimpleNamespace(label="A", null_limits=limits, omitted_nulls=left, insensitive_nulls=deaf)
    text = "\n".join(plain_summary.signal(_signal([_entry("A", coverage), _entry("B")], [combo])))
    assert says in text
    if not limits:
        assert "p = 0.48" not in text


def test_background_first_is_said_as_the_aic_ranking_and_close_candidates_as_comparable() -> None:
    """OI-05: "no candidate describes the events better than no signal" overstated an AIC ranking (a candidate with
    q0 = 1 does fit better, before its penalty); "cannot be told apart" overstated ΔAIC ≤ 2."""
    from adroit.inference.dm_tournament import NULL
    text = "\n".join(plain_summary.signal(_signal([_entry(NULL), _entry("A")])))
    assert "once each candidate's free parameter is penalised (AIC), no candidate is preferred to no signal" in text
    assert "describes the events better" not in text
    close = "\n".join(plain_summary.signal(_signal([_entry("A"), _entry("B")])))
    assert "1 other candidate has comparable statistical support (ΔAIC ≤ 2)" in close
    assert "cannot be told apart" not in close and "indistinguishable" not in GLOSSARY["ΔAIC"]
