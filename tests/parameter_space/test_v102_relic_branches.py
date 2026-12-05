"""OT-15 (1.0.2, the owner's request of 2026-11-25): the plane draws the relic curve through the refined thermal
solutions, branch by branch, a gap they do not establish left open; the coarse grid's contour beneath it, thin, grey
and dashed, labelled as a grid interpolation (it had been drawn solid, and could join branches no solution supports)."""
from __future__ import annotations

from types import SimpleNamespace

import matplotlib
import matplotlib.axes

from adroit.parameter_space import plots
from adroit.parameter_space.classes import Point
from adroit.parameter_space.thermal import ThermalRoot

matplotlib.use("Agg")
XS, YS = [1.0, 2.0, 3.0, 4.0], [1.0, 2.0, 3.0]


def _root(x, y_low, y_high, converged=True):
    """A refined solution on the vertical grid edge at x between y_low and y_high."""
    return ThermalRoot(point=Point(m_chi=x, m_med=1000.0, g_chi=(y_low + y_high) / 2), omega_h2=0.12, target=0.12,
                       converged=converged, bracket=((x, y_low), (x, y_high)))


# Ωh² on the grid (row-major, y outer): below the target on y = 1, above it on y = 2 and 3, so the contour crosses
# every vertical edge between y = 1 and 2
LOW_ROW = [0.05, 0.05, 0.05, 0.05, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2]
# crossing between y = 1 and 2 at x = 1, 2, between y = 2 and 3 at x = 3, 4, and along y = 2 between x = 2 and 3
STEP = [0.05, 0.05, 0.05, 0.05, 0.2, 0.2, 0.05, 0.05, 0.2, 0.2, 0.2, 0.2]


def _grid(omega, xs=XS, ys=YS):
    return SimpleNamespace(xs=xs, ys=ys, points=[SimpleNamespace(omega_h2=w) for w in omega])


def _branches(roots, omega=LOW_ROW):
    return plots.relic_branches(_grid(omega), SimpleNamespace(root_attempts=roots, target=0.12))


def test_one_branch_runs_through_every_refined_solution_in_order() -> None:
    [branch] = _branches([_root(3.0, 1.0, 2.0), _root(1.0, 1.0, 2.0), _root(4.0, 1.0, 2.0), _root(2.0, 1.0, 2.0)])
    assert [p.m_chi for p in branch] in ([1.0, 2.0, 3.0, 4.0], [4.0, 3.0, 2.0, 1.0])


def test_a_missing_solution_leaves_the_gap_open() -> None:
    """The solution at x = 3 did not converge: its cells hold one solution each, so nothing is bridged across them."""
    found = _branches([_root(1.0, 1.0, 2.0), _root(2.0, 1.0, 2.0), _root(3.0, 1.0, 2.0, converged=False),
                       _root(4.0, 1.0, 2.0)])
    assert sorted(len(b) for b in found) == [1, 2]


def test_two_branches_the_coarse_contour_could_join_stay_two() -> None:
    """The crossing along y = 2 between x = 2 and 3 was not refined: the coarse contour joins the two pieces through
    it, the solutions do not."""
    found = _branches([_root(1.0, 1.0, 2.0), _root(2.0, 1.0, 2.0), _root(3.0, 2.0, 3.0), _root(4.0, 2.0, 3.0)], STEP)
    assert sorted(sorted(p.m_chi for p in b) for b in found) == [[1.0, 2.0], [3.0, 4.0]]


SADDLE = [0.2, 0.05, 0.05, 0.2]            # a 2 × 2 grid whose cell is crossed on all four edges


def _saddle(converged=(True, True, True, True)):
    edge = lambda a, b, p, c: ThermalRoot(point=p, omega_h2=0.12, target=0.12, converged=c, bracket=(a, b))  # noqa
    return [edge((1.0, 1.0), (2.0, 1.0), Point(m_chi=1.5, m_med=1.0, g_chi=1.0), converged[0]),
            edge((1.0, 2.0), (2.0, 2.0), Point(m_chi=1.5, m_med=1.0, g_chi=2.0), converged[1]),
            edge((1.0, 1.0), (1.0, 2.0), Point(m_chi=1.0, m_med=1.0, g_chi=1.5), converged[2]),
            edge((2.0, 1.0), (2.0, 2.0), Point(m_chi=2.0, m_med=1.0, g_chi=1.5), converged[3])]


def _saddle_branches(roots):
    return plots.relic_branches(_grid(SADDLE, [1.0, 2.0], [1.0, 2.0]), SimpleNamespace(root_attempts=roots,
                                                                                      target=0.12))


def test_a_saddle_cell_joins_nothing() -> None:
    """A cell crossed on all four edges is ambiguous: none of its solutions is joined through it."""
    found = _saddle_branches(_saddle())
    assert all(len(b) == 1 for b in found) and len(found) == 4


def test_a_saddle_with_two_failed_refinements_still_joins_nothing() -> None:
    """The auditor's OS-01: two of the four refinements failed, and the two solutions left (of different branches) had been
    joined across the cell. The cell is read from the grid: four crossings, so none is joined."""
    found = _saddle_branches(_saddle((False, True, False, True)))
    assert sorted(len(b) for b in found) == [1, 1]


def test_a_saddle_with_two_crossings_never_attempted_joins_nothing() -> None:
    """The refinement limit: two of the cell's crossings were never attempted (no root attempt at all)."""
    found = _saddle_branches([r for k, r in enumerate(_saddle()) if k in (1, 3)])
    assert sorted(len(b) for b in found) == [1, 1]


def test_a_cell_with_a_corner_not_evaluated_joins_nothing() -> None:
    omega = list(LOW_ROW)
    omega[1] = None                                               # (x = 2, y = 1): outside the model's domain
    found = _branches([_root(1.0, 1.0, 2.0), _root(2.0, 1.0, 2.0), _root(3.0, 1.0, 2.0), _root(4.0, 1.0, 2.0)], omega)
    assert sorted(sorted(p.m_chi for p in b) for b in found) == [[1.0], [2.0], [3.0, 4.0]]


def test_the_plane_draws_each_branch_and_names_both_lines(tmp_path, monkeypatch) -> None:
    labels, lines = [], []
    real_legend, real_plot = matplotlib.axes.Axes.legend, matplotlib.axes.Axes.plot
    monkeypatch.setattr(matplotlib.axes.Axes, "legend", lambda self, handles=(), **k: (
        labels.extend(h.get_label() for h in handles), real_legend(self, handles=handles, **k))[1])
    monkeypatch.setattr(matplotlib.axes.Axes, "plot", lambda self, *a, **k: (
        lines.append((list(a[0]), k.get("color"))), real_plot(self, *a, **k))[1])
    request = SimpleNamespace(x=SimpleNamespace(parameter="m_chi", log=False),
                              y=SimpleNamespace(parameter="g_chi", log=False), model_class=SimpleNamespace(name="m"))
    omega = STEP
    scan = SimpleNamespace(points=[SimpleNamespace(excluded={}, omega_h2=w) for w in omega], xs=XS, ys=YS,
                           request=request)
    roots = [_root(1.0, 1.0, 2.0), _root(2.0, 1.0, 2.0), _root(3.0, 2.0, 3.0), _root(4.0, 2.0, 3.0)]
    plots.plane(scan, SimpleNamespace(crossings=[], target=0.12, root_attempts=roots), tmp_path / "p.png")
    drawn = [x for x, colour in lines if colour == "black"]
    assert sorted(sorted(x) for x in drawn) == [[1.0, 2.0], [3.0, 4.0]]
    assert any(label.startswith("Ωh² = 0.12 through the refined solutions (2 branches") for label in labels)
    assert "Ωh² = 0.12, grid interpolation only" in labels
