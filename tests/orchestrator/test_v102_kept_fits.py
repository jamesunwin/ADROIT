"""OT-12 (1.0.2; the owner, 2026-11-28: kept in the data only): a resolved fit below the anomaly-fit criterion keeps
its statistic and interval in the result, the report and points.csv; the plane draws only those meeting it. No 3σ cut
anywhere: √q0 = 2.7 and 3.1 are treated alike."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from adroit.evidence import exports
from adroit.orchestrator import single_idea as si
from tests.orchestrator.test_single_idea_eos import _study

Z = {10.0: 0.8, 20.0: 1.2, 30.0: 2.7, 40.0: 3.1}


@pytest.fixture
def result(tmp_path):
    done = _study(tmp_path, excluded_above=1e9, masses=tuple(Z), physical=True, q0_of=lambda m: Z[m] ** 2)
    return done.model_copy(update={"band": [b.model_copy(update={"fitted_68": (0.4, 0.6)}) for b in done.band]})


def test_every_fit_is_kept_and_only_the_criterion_changes_its_label(result) -> None:
    band = {b.m_chi: b for b in result.band}
    assert set(band) == set(Z)                                                   # the result keeps all four
    assert {m: si._fit_state(b) for m, b in band.items()} == {10.0: "below", 20.0: "eligible", 30.0: "eligible",
                                                               40.0: "eligible"}
    table = "\n".join(si._band_table(result.band))
    for m, z in Z.items():
        assert f"| {m:.3g} | 2.00 / {z:.2f}" in table                          # every statistic in the report
    assert "| 10 | 2.00 / 0.80 (below the criterion; not eligible)" in table
    assert "3.10 (" not in table and "2.70 (" not in table                     # 2.7 and 3.1 alike, unlabelled
    report = si.report(result)
    assert si.KEPT_BELOW in report and "not a joint mass–coupling confidence region" in report
    drawn = [row[0] for row in si.plane_overlays(result)["band"]]
    assert drawn == [20.0, 30.0, 40.0]                                         # the plane: only those meeting it


def test_points_csv_lists_every_fit_with_its_state_and_interval(result, monkeypatch) -> None:
    bare = result.model_copy(update={"band": [b.model_copy(update={"evaluation": None}) for b in result.band],
                                     "thermal": [], "eos_thermal": {}, "track1": None})
    snapshot = SimpleNamespace(workflow="single_idea", result=bare,
                               envelope=SimpleNamespace(context=None, engine_mapping={}))
    monkeypatch.setattr(exports, "held", lambda where, presentation=False: SimpleNamespace(saved=lambda: snapshot))
    rows = {r["point"]: r for r in exports.table("unused") if r["observable"] == "signal_fit"}
    assert sorted(rows) == ["fitted:0", "fitted:1", "fitted:2", "fitted:3"]
    for k, z in enumerate(Z.values()):
        assert rows[f"fitted:{k}"]["value"] == pytest.approx(z)
        assert rows[f"fitted:{k}"]["units"] == "sqrt(q0), bounded physical fit"
        assert "fixed-mass one-parameter 68% likelihood interval 0.4–0.6" in rows[f"fitted:{k}"]["reasons"]
    assert rows["fitted:0"]["reasons"].startswith("below the declared anomaly-fit threshold (kept; not drawn")
    assert all(rows[f"fitted:{k}"]["reasons"].startswith("meets the anomaly-fit criterion;") for k in (1, 2, 3))
