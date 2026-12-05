"""OT-16 (1.0.2; the owner, 2026-11-25): the plane marks a point only for a warning that could change its verdict, with
why; every other approximation stays in the report. A B − L-like point carrying the study's five kinds of warning is
not marked; a top-philic point, a light-mediator Sommerfeld point and a point a recast alone decides are."""
from __future__ import annotations

from adroit.parameter_space.classes import Point
from adroit.parameter_space.scan import PointResult
from adroit.parameter_space.verdict import Crossing, verdict_warnings

TOP = "direct detection (tree): the top's vector and axial currents are dropped (C61t)"
SOMMERFELD = ("long-range effects (G7), chi chi~: the Sommerfeld effect in channels 1 (α_eff +0.00318); bound-state "
              "formation not computed for this structure (it would lower Ωh²)")
RECAST = ("record atlas-1903.06248-dilepton: the K-factor and acceptance is borrowed from another analysis (ATLAS's "
          "Z′_SSM fiducial σB); an unsigned audit note")
ANTIPROTONS = ("antiprotons (AMS-02): excluded under the aggressive propagation model (ratio 2.2) but not under the "
               "chosen conservative one; flagged, not counted as an exclusion")
G_STAR = "new states lighter than T_f = 10 GeV (BL) would add to g*; Ωh² uses the Standard Model's g*"
DILEPTON = "LHC dilepton resonances (ATLAS)"


def _point(m_chi=330.0, m_med=379.0, excluded=(), flags=(), ratios=None, sigma=1e-44, limit=1e-46, chi2=None,
           allowed=("antiprotons (AMS-02)", DILEPTON, "direct detection")):
    """A point compared with the given constraints: those in ``excluded`` exclude it, the rest of ``allowed`` do not."""
    p = Point(m_chi=m_chi, m_med=m_med, g_chi=1.0, g_q=0.25)
    r = PointResult(point=p, omega_h2=0.12, dd_kind="SI", dd_sigma_cm2=sigma, dd_limit_cm2=limit,
                    excluded={**{k: False for k in allowed}, **{k: True for k in excluded}}, ratios=ratios or {},
                    chi2=chi2 or {})
    return Crossing(point=p, status="excluded" if excluded else "viable", kind="contour", converged=True,
                    excluded_by=list(excluded), flags=list(flags), evaluation=r)


def test_the_b_minus_l_point_s_warnings_cannot_change_its_exclusion() -> None:
    c = _point(m_med=10.0, excluded=("direct detection", "muon g−2", DILEPTON),
               flags=(TOP, SOMMERFELD, RECAST, ANTIPROTONS, G_STAR), ratios={DILEPTON: 3.0},
               chi2={"muon g−2": 3492.0})
    assert verdict_warnings(c) == []


def test_a_top_philic_point_with_no_tree_level_rate_is_marked() -> None:
    c = _point(flags=(TOP,), sigma=0.0)
    [(flag, why)] = verdict_warnings(c)
    assert flag == TOP and "tree-level direct-detection rate is zero" in why
    assert verdict_warnings(_point(flags=(TOP,), sigma=1e-48)) == []      # light quarks couple: informational


def test_a_light_mediator_sommerfeld_point_is_marked_where_the_force_is_long_range() -> None:
    long_range = _point(m_chi=1000.0, m_med=1.0, flags=(SOMMERFELD,), sigma=1e-48)     # 1 GeV ≤ 0.00318 × 1000 GeV
    [(flag, why)] = verdict_warnings(long_range)
    assert flag == SOMMERFELD and "relic root" in why
    assert verdict_warnings(_point(m_chi=1000.0, m_med=50.0, flags=(SOMMERFELD,), sigma=1e-48)) == []


def test_a_point_a_recast_alone_decides_is_marked_and_one_it_shares_is_not() -> None:
    alone = _point(excluded=(DILEPTON,), flags=(RECAST,), ratios={DILEPTON: 1.3})
    [(flag, why)] = verdict_warnings(alone)
    assert flag == RECAST and f"{DILEPTON} alone excludes it, by a factor 1.3" in why
    assert verdict_warnings(_point(excluded=(DILEPTON,), flags=(RECAST,), ratios={DILEPTON: 5.0})) == []
    shared = _point(excluded=(DILEPTON, "direct detection"), flags=(RECAST,), ratios={DILEPTON: 1.3})
    assert verdict_warnings(shared) == []


def test_an_exclusion_only_another_propagation_model_finds_marks_an_allowed_point() -> None:
    [(flag, _)] = verdict_warnings(_point(flags=(ANTIPROTONS,), sigma=1e-48))
    assert flag == ANTIPROTONS



def test_a_warning_tied_to_none_of_the_point_s_comparisons_still_marks_it() -> None:
    [(flag, why)] = verdict_warnings(_point(excluded=("direct detection",), flags=("a record's edge: read at its edge",)))
    assert "not tied to one of the point's comparisons" in why
