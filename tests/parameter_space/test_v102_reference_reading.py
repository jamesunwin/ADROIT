"""OT-09 (1.0.2; the owner, 2026-11-24): a point's label leads with what the calculation found at the reference
halo; the halo region qualifies it. "Allowed (halo-sensitive)", not "pending"; "pending" only where the reference
calculation reaches no verdict. The counts, the level and the certificate are unchanged: only the words."""
from __future__ import annotations

from types import SimpleNamespace

import matplotlib
import matplotlib.axes
import pytest

from adroit.parameter_space.certification import central_allowance, status_words
from adroit.parameter_space.classes import Point
from adroit.parameter_space.halo_region import INCOMPLETE, SENSITIVE
from adroit.parameter_space.verdict import Crossing, Verdict

matplotlib.use("Agg")


def _crossing(halo=SENSITIVE, nominal="viable", pending=None, m=100.0, status="pending", by=()) -> Crossing:
    return Crossing(point=Point(m_chi=m, m_med=1000.0, g_chi=0.1), status=status, kind="contour", converged=True,
                    halo=halo, nominal_status=nominal, nominal_excluded_by=list(by), excluded_by=[],
                    pending=pending if pending is not None else [f"halo: {halo} over the tested region (…)"])


@pytest.mark.parametrize("halo, words", [(SENSITIVE, "allowed (halo-sensitive)"),
                                         (INCOMPLETE, "allowed (halo coverage incomplete)")])
def test_a_point_allowed_at_the_centre_leads_with_that(halo, words) -> None:
    c = _crossing(halo)
    assert central_allowance(c) == words and status_words(c) == words
    assert c.status == "pending"                              # not robust: what is decided is unchanged


def test_pending_stays_where_the_reference_calculation_reaches_no_verdict() -> None:
    assert status_words(_crossing(nominal="pending")) == "pending"
    assert status_words(_crossing(pending=["halo: halo-sensitive (…)", "LHC searches: not computed here"])) == "pending"
    excluded = _crossing(nominal="excluded", by=["direct detection"])
    assert status_words(excluded).startswith("excluded at the central SHM")             # as before


def test_the_point_table_its_filter_the_plane_and_the_headline_read_it(tmp_path, monkeypatch) -> None:
    from adroit.orchestrator.track1 import level_label
    from adroit.parameter_space import plots
    from adroit.ui.points import COLOURS
    crossings = [_crossing(m=100.0), _crossing(halo=INCOMPLETE, m=300.0)]
    v = Verdict(level="pending", summary="", target=0.12, crossings=crossings, unresolved=["halo robustness"])
    assert level_label(v) == ("VIABLE AT THE CENTRAL SHM (HALO COVERAGE INCOMPLETE; HALO-SENSITIVE; NOT ROBUST "
                              "ACROSS THE HALO REGION)")
    assert {"allowed (halo-sensitive)", "allowed (halo coverage incomplete)"} <= set(COLOURS)
    labels = []
    real = matplotlib.axes.Axes.legend
    monkeypatch.setattr(matplotlib.axes.Axes, "legend", lambda self, handles=(), **k: (
        labels.extend(h.get_label() for h in handles), real(self, handles=handles, **k))[1])
    request = SimpleNamespace(x=SimpleNamespace(parameter="m_chi", log=True),
                              y=SimpleNamespace(parameter="g_chi", log=True), model_class=SimpleNamespace(name="m"))
    scan = SimpleNamespace(points=[SimpleNamespace(excluded={}, omega_h2=None) for _ in range(9)],
                           xs=[50.0, 150.0, 500.0], ys=[0.01, 0.1, 1.0], request=request)
    plots.plane(scan, v, tmp_path / "p.png")
    assert "relic contour: allowed (halo-sensitive)" in labels
    assert "relic contour: allowed (halo coverage incomplete)" in labels and "relic contour: pending" not in labels
