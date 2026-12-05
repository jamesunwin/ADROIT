"""The plots of a Track 1 report (DM13): the parameter plane, and direct detection along the relic contour."""

from __future__ import annotations

from pathlib import Path

import math

import numpy as np

from adroit.parameter_space import limits
from adroit.parameter_space.scan import ScanResult
from adroit.parameter_space.verdict import Verdict

COLOURS = {"direct detection": "tab:blue", "gamma rays (Fermi-LAT dwarfs)": "tab:green",
           "capture in the Sun (IceCube)": "tab:orange", "colliders (CMS)": "0.55", "perturbativity": "tab:purple",
           "invisible Higgs width (ATLAS)": "tab:brown", "invisible Z width (LEP)": "tab:pink"}
STATUS = {"viable": "tab:green", "pending": "gold", "excluded": "tab:red"}
# the hatches of the constraints COLOURS does not shade: every exclusion is drawn, none left to the notes (the owner,
# 2026-11-26: the CMS dijet search excluded the whole axial plane and nothing showed it)
HATCHES = ("\\\\\\", "xx", "...", "++", "||", "--", "oo", "**")
LABELS = {"m_chi": "dark matter mass m_χ (GeV)", "m_med": "mediator mass (GeV)", "g_chi": "g_χ", "g_q": "g_q",
          "g_l": "g_ℓ"}


def _label(result: ScanResult, slot: str) -> str:
    cls = result.request.model_class
    return subscripts(cls.label(slot) if hasattr(cls, "label") and cls.label(slot) != slot else LABELS.get(slot, slot))


def subscripts(text: str) -> str:
    """An axis label with its subscripts typeset (m_S → m with subscript S, λ_hs → λ with subscript hs), where the
    underscore had been printed (the workbench review, 2026-10-15)."""
    import re
    return re.sub(r"([A-Za-zλχμφψηξ])_([A-Za-z0-9ℓχμ]+)", lambda m: f"${m.group(1)}_{{\\mathrm{{{m.group(2)}}}}}$", text)


JOINT_MARKS = {   # a crossing's joint reading on Explain a signal's plane (``assessment.joint``): marker, colour, words
    "explains": ("*", "tab:green", "a joint thermal explanation of the signal"),
    "explains_one_halo": ("*", "tab:green", "a joint thermal explanation of the signal"),
    "explains_published_halo": ("*", "gold", "meets the signal and survives, at different halo assignments"),
    "excluded": ("o", "tab:red", "excluded at the reference halo"),
    "does_not_explain": ("o", "white", "does not explain the signal"),
}


def relic_branches(result, verdict) -> list[list]:
    """The refined thermal solutions (``verdict.root_attempts``, converged, each with the grid ``bracket`` it was found
    on) joined into branches (OT-15, the owner's request of 2026-11-25): two are joined only where the grid establishes
    that the contour passes straight through a cell, entering by one and leaving by the other. A cell is read from the
    grid itself, never from the solutions alone (the auditor's OS-01: two failed refinements of a four-crossing cell had left
    two solutions of different branches, and they were joined): its four corners must be evaluated, none on the target
    itself, and exactly two of its edges change sign, each holding one converged solution. Any other cell (a saddle,
    an edge whose refinement failed or was never attempted, a corner not evaluated) joins none: a gap the solutions do
    not establish is left open, never bridged. A solution at a grid point stands alone. Each branch is ordered along its
    path, from an end; a closed one is closed where its ends share a cell. A result without brackets (written before
    them) has no branches."""
    import math
    from collections import defaultdict
    xs, ys = list(result.xs), list(result.ys)
    nx, ny = len(xs), len(ys)
    ix, iy = {v: i for i, v in enumerate(xs)}, {v: j for j, v in enumerate(ys)}
    target = getattr(verdict, "target", None)
    points = list(getattr(result, "points", None) or [])
    graded = len(points) == nx * ny and isinstance(target, (int, float)) and target > 0

    def side(i: int, j: int) -> int | None:
        """The corner's side of the target (-1 below, +1 above); None where it is not evaluated or is on it."""
        w = points[j * nx + i].omega_h2
        if w is None or not math.isfinite(w) or w < 0 or abs(w / target - 1) < 1e-10:
            return None
        return 1 if w > target else -1

    nodes: list[tuple[object, frozenset | None]] = []
    on_edge: dict[frozenset, list[int]] = defaultdict(list)
    for r in getattr(verdict, "root_attempts", None) or []:
        if r.point is None or r.bracket is None:
            continue
        (xa, ya), (xb, yb) = r.bracket
        if xa not in ix or xb not in ix or ya not in iy or yb not in iy:
            continue
        a, b = (ix[xa], iy[ya]), (ix[xb], iy[yb])
        edge = frozenset((a, b)) if a != b and abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 else None
        if edge is not None:
            on_edge[edge].append(len(nodes) if r.converged else -1)       # a failed attempt still marks its edge
        if r.converged:
            nodes.append((r.point, edge))
    joined = defaultdict(set)
    if graded:
        for i in range(nx - 1):
            for j in range(ny - 1):
                corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                sides = [side(*c) for c in corners]
                if None in sides:
                    continue
                crossed = [frozenset((corners[k], corners[(k + 1) % 4])) for k in range(4)
                           if sides[k] != sides[(k + 1) % 4]]
                if len(crossed) != 2:
                    continue
                held = [on_edge.get(e, []) for e in crossed]
                if any(len(h) != 1 or h[0] < 0 for h in held):
                    continue
                a, b = held[0][0], held[1][0]
                joined[a].add(b)
                joined[b].add(a)
    seen, branches = set(), []
    for start in sorted(range(len(nodes)), key=lambda n: (len(joined[n]) != 1, n)):     # ends first
        if start in seen:
            continue
        path, current = [start], start
        seen.add(start)
        while nxt := sorted(m for m in joined[current] if m not in seen):
            current = nxt[0]
            path.append(current)
            seen.add(current)
        if len(path) > 2 and path[0] in joined[path[-1]]:          # a closed branch
            path.append(path[0])
        branches.append([nodes[k][0] for k in path])
    return branches


def plane(result: ScanResult, verdict: Verdict, path: Path, title: str = "",
          band: list[tuple[float, float, float, float]] | None = None, signal: list[str] | None = None,
          assessments=None, joint: list[str] | None = None, signal_label: str = "",
          band_pieces: list[tuple[float, float, float]] | None = None, warning_marks: bool = True,
          signal_region: bool = False) -> Path:
    """Each constraint's excluded region, the Ωh² = target contour, and the contour's points by status.

    ``warning_marks``: draw a diamond on each thermal point whose report carries a warning (the default, as every
    study's plot). False leaves them out, the warnings staying in the report (the paper's B − L figure, 2026-11-25;
    1.0.2 keeps a mark only for a warning that could change the verdict, OT-16).

    ``band``: an anomaly's 68% best-fit region as (m_χ, x low, best, high),
    where x is the scanned physical parameter m_med or g_chi: fixed-mass physical-fit intervals, not a joint confidence
    region across mass and coupling.

    The shading is each constraint's exclusion at the reference halo (the region's centre over a halo region), and so
    are the markers: a contour point excluded there whose exclusion is not established throughout the region is drawn
    excluded with a distinct outline, never as plain pending (the owner's plan of 2026-11-24, section 3), read from
    the stored assessment (``assessment.from_crossing``; ``assessments`` where the study stored them).

    Every constraint that excludes somewhere is drawn: those in ``COLOURS`` shaded, every other hatched
    (``HATCHES``), each named in the legend (the owner, 2026-11-26).

    Explain a signal's plane (``band`` given) colours each thermal point by whether it lies inside the fitted 68%
    interval at its mass, the band as drawn (interpolated in log mass between the fitted masses; outside it below or
    above them). Its signal assessment is in the report; ``signal_region`` also draws, hatched, where each scan point's
    physical prediction meets the signal criterion (2ΔlnL ≥ 1 against background alone; off by default, the owner,
    2026-11-26: beside the 68% band it read as a second fit region). Without a band, ``joint`` (each crossing's row of
    the decision table) sets the markers.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    xs, ys = np.array(result.xs), np.array(result.ys)
    shape = (len(ys), len(xs))
    plt.rcParams.update({"hatch.linewidth": 0.35, "hatch.color": "0.45"})   # thin, light: every exclusion shown,
    fig, ax = plt.subplots(figsize=(7.5, 6))                                 # the points and band still legible
    handles = []
    from adroit.parameter_space.verdict import established_exclusions
    shown = [established_exclusions(p) for p in result.points]   # a record of unknown version shades nothing (RB-01)
    for name, colour in COLOURS.items():
        grid = np.array([np.nan if e.get(name) is None else float(e[name]) for e in shown]).reshape(shape)
        if np.nansum(grid) > 0:
            ax.contourf(xs, ys, grid, levels=[0.5, 1.5], colors=[colour], alpha=0.3)
            handles.append(plt.Rectangle((0, 0), 1, 1, color=colour, alpha=0.3, label=f"excluded: {name}"))
    others = sorted({k for e in shown for k, v in e.items() if v and k not in COLOURS})
    for name, hatch in zip(others, HATCHES * (len(others) // len(HATCHES) + 1)):
        grid = np.array([np.nan if e.get(name) is None else float(e[name]) for e in shown]).reshape(shape)
        ax.contourf(xs, ys, grid, levels=[0.5, 1.5], colors="none", hatches=[hatch], zorder=2)
        ax.contour(xs, ys, np.nan_to_num(grid), levels=[0.5], colors="0.45", linewidths=0.5, zorder=2)
        handles.append(plt.Rectangle((0, 0), 1, 1, facecolor="none", edgecolor="0.45", hatch=hatch,
                                     label=f"excluded: {name}"))
    omega = np.array([p.omega_h2 or np.nan for p in result.points]).reshape(shape)
    if np.isfinite(omega).any() and np.nanmin(omega) < verdict.target < np.nanmax(omega):   # beneath, thin (OT-15)
        ax.contour(xs, ys, omega, levels=[verdict.target], colors="0.6", linewidths=0.8, linestyles="--")
        handles.append(plt.Line2D([], [], color="0.6", lw=0.8, ls="--",
                                  label=f"Ωh² = {verdict.target:.3g}, grid interpolation only"))
    x_of = lambda p: getattr(p, result.request.x.parameter)      # noqa: E731
    y_of = lambda p: getattr(p, result.request.y.parameter)      # noqa: E731
    branches = [b for b in relic_branches(result, verdict) if len(b) >= 2]
    for branch in branches:              # the relic curve through the refined solutions, branch by branch (OT-15)
        ax.plot([x_of(p) for p in branch], [y_of(p) for p in branch], color="black", lw=1.8, zorder=3)
    if branches:
        k = len(branches)
        handles.append(plt.Line2D([], [], color="black", lw=1.8,
                                  label=f"Ωh² = {verdict.target:.3g} through the refined solutions ({k} branch"
                                        f"{'' if k == 1 else 'es'}; a gap they do not establish left open)"))
    if signal_region and signal is not None and len(signal) == len(result.points):
        meets = np.array([1.0 if s == "meets" else 0.0 for s in signal]).reshape(shape)
        if meets.any():
            ax.contourf(xs, ys, meets, levels=[0.5, 1.5], colors="none", hatches=["///"], zorder=3)
            ax.contour(xs, ys, meets, levels=[0.5], colors="magenta", linestyles="--", linewidths=1.2, zorder=3)
            handles.append(plt.Rectangle((0, 0), 1, 1, facecolor="none", edgecolor="magenta", hatch="///",
                                         label=signal_label or "meets the signal criterion"))
        unassessed = [r.point for r, s in zip(result.points, signal) if s == "unassessed"]
        if unassessed:
            ax.scatter([x_of(p) for p in unassessed], [y_of(p) for p in unassessed], marker="x", s=10, color="0.45",
                       linewidths=0.6, zorder=3)
            handles.append(plt.Line2D([], [], marker="x", ls="", color="0.45", label="signal not assessed here"))
    contour = [(i, c) for i, c in enumerate(verdict.crossings) if c.kind == "contour" and c.converged]
    banded = bool(band) and result.request.y.parameter == "m_chi" and result.request.x.parameter in ("m_med", "g_chi")
    if banded:
        rows = sorted(band)
        pieces: dict[float, list[tuple[float, float]]] = {}
        for m, lo, hi in band_pieces or []:                # a fitted mass whose 68% region is disconnected
            pieces.setdefault(m, []).append((lo, hi))
        fitted = sorted({r[0] for r in rows} | set(pieces))
        logx = bool(result.request.x.log) and all(v > 0 for r in rows for v in (r[1], r[3]))

        def axis(v):                # the coupling as the axis draws it: the fill joins its vertices in this coordinate
            return math.log(v) if logx else v

        def inside(p) -> bool | None:
            """Inside the fitted 68% interval at the point's mass (RE-02, RE-03): at a fitted mass, its own
            interval or pieces; between two fitted masses, the band as drawn (interpolated in log mass, and in log
            coupling on a log axis); None (not established) next to a disconnected fitted mass, whose connectivity the
            band does not establish, and outside the fitted masses, False."""
            m, x = p.m_chi, x_of(p)
            if not fitted or not fitted[0] <= m <= fitted[-1]:
                return False
            exact = next((f for f in fitted if math.isclose(f, m, rel_tol=1e-9)), None)
            if exact is not None:
                if exact in pieces:
                    return any(lo <= x <= hi for lo, hi in pieces[exact])
                row = next(r for r in rows if r[0] == exact)
                return bool(row[1] <= x <= row[3])
            below = max(f for f in fitted if f < m)
            above = min(f for f in fitted if f > m)
            if below in pieces or above in pieces:
                return None
            if logx and x <= 0:
                return False
            ms = np.log([r[0] for r in rows])
            lo = np.interp(math.log(m), ms, [axis(r[1]) for r in rows])
            hi = np.interp(math.log(m), ms, [axis(r[3]) for r in rows])
            return bool(lo <= axis(x) <= hi)
        aligned = assessments is not None and len(assessments) == len(verdict.crossings)
        stored_words = {"inside": True, "outside": False, "unresolved": None}

        def membership(i, p) -> bool | None:
            """The study's own reading where it stored one (OT-17: the bounded fit at the point's mass, which the joint
            reading uses), else the band as drawn (``inside``)."""
            s = assessments[i].signal if aligned else None
            if s is not None and s.interval in stored_words:
                return stored_words[s.interval]
            return inside(p)
        for flag, face, words in ((True, STATUS["excluded"], "inside the fitted 68% interval at its mass"),
                                  (False, "white", "outside it"),
                                  (None, "lightgrey", "not established (next to a disconnected interval, or the fit "
                                                      "at its mass unresolved)")):
            pts = [c.point for i, c in contour if membership(i, c.point) is flag]
            if pts:
                ax.scatter([x_of(p) for p in pts], [y_of(p) for p in pts], s=24, color=face, edgecolor="black",
                           linewidths=0.6, zorder=6)
                handles.append(plt.Line2D([], [], marker="o", ls="", color=face, markeredgecolor="black",
                                          label=f"Ωh² = {verdict.target:.3g}: {words}"))
    elif joint is not None and len(joint) == len(verdict.crossings):
        shown = set()
        for i, c in contour:
            marker, colour, words = JOINT_MARKS.get(joint[i], ("o", "gold", "unresolved"))
            ax.scatter([x_of(c.point)], [y_of(c.point)], s=70 if marker == "*" else 24, marker=marker, color=colour,
                       edgecolor="black", linewidths=0.5, zorder=6)
            if words not in shown:
                shown.add(words)
                handles.append(plt.Line2D([], [], marker=marker, ls="", color=colour, markeredgecolor="black",
                                          label=f"relic contour: {words}"))
    else:
        from adroit.parameter_space.assessment import from_crossing
        read = assessments if assessments is not None and len(assessments) == len(verdict.crossings) else \
            [from_crossing(c) for c in verdict.crossings]
        central = {i for i, c in contour if c.status != "excluded" and read[i].experimental.state == "excluded"}
        # allowed at the reference halo, the region qualifying it: drawn allowed, edged, and said so (OT-09)
        from adroit.parameter_space.certification import central_allowance
        allowed = {i: words for i, c in contour if i not in central and (words := central_allowance(c))}
        for words in dict.fromkeys(allowed.values()):
            pts = [c.point for i, c in contour if allowed.get(i) == words]
            ax.scatter([x_of(p) for p in pts], [y_of(p) for p in pts], s=26, color=STATUS["viable"],
                       edgecolor="darkorange", linewidths=1.6, zorder=5)
            handles.append(plt.Line2D([], [], marker="o", ls="", color=STATUS["viable"], markeredgecolor="darkorange",
                                      markeredgewidth=1.6, label=f"relic contour: {words}"))
        for status, colour in STATUS.items():
            pts = [c.point for i, c in contour if c.status == status and i not in central and i not in allowed]
            if pts:
                ax.scatter([x_of(p) for p in pts], [y_of(p) for p in pts], s=22, color=colour,
                           edgecolor="black", linewidths=0.4, zorder=5)
                handles.append(plt.Line2D([], [], marker="o", ls="", color=colour, markeredgecolor="black",
                                          label=f"relic contour: {status}"))
        groups: dict[str, list] = {}
        for i, c in contour:
            if i in central:
                groups.setdefault(_why_held(c, read[i]), []).append(c.point)
        for words, pts in groups.items():      # each by its own reason (a label had blamed the halo for every one)
            ax.scatter([x_of(p) for p in pts], [y_of(p) for p in pts], s=30, color=STATUS["excluded"],
                       edgecolor="gold", linewidths=1.6, zorder=5)
            handles.append(plt.Line2D([], [], marker="o", ls="", color=STATUS["excluded"], markeredgecolor="gold",
                                      markeredgewidth=1.6, label=f"relic contour: {words}"))
    if band and result.request.y.parameter == "m_chi" and result.request.x.parameter in ("m_med", "g_chi"):
        rows = sorted(band)
        ys_b = [r[0] for r in rows]
        lo = [min(r[1], xs.max() * 10) for r in rows]
        hi = [min(r[3], xs.max() * 10) for r in rows]
        ax.fill_betweenx(ys_b, lo, hi, color="magenta", alpha=0.25, zorder=4)
        ax.plot([r[2] for r in rows], ys_b, color="magenta", lw=1.6, zorder=4)
        handles.append(plt.Rectangle((0, 0), 1, 1, color="magenta", alpha=0.4,
                                     label="the physical fit's 68% interval at each fixed mass (not a joint region)"))
        ax.set_xlim(xs.min(), xs.max())
    if band_pieces and result.request.y.parameter == "m_chi" and result.request.x.parameter in ("m_med", "g_chi"):
        for m, lo, hi in band_pieces:                 # a disconnected 68% region: each piece, never a span over a gap
            ax.plot([lo, hi], [m, m], color="magenta", lw=2.4, solid_capstyle="butt", zorder=4)
        handles.append(plt.Line2D([], [], color="magenta", lw=2.4,
                                  label="the physical fit's disconnected 68% intervals at a fixed mass"))
    from adroit.parameter_space.verdict import verdict_warnings
    # a mark only where a warning could change the verdict (OT-16), with its reason in the report; never an
    # informational note (1.0.1); none where the caller leaves the marks to the report (``warning_marks``)
    flagged = [c.point for c in verdict.crossings if warning_marks and verdict_warnings(c)]
    if flagged:
        ax.scatter([getattr(p, result.request.x.parameter) for p in flagged],
                   [getattr(p, result.request.y.parameter) for p in flagged], s=110, facecolors="none",
                   edgecolors="crimson", linewidths=1.4, marker="X", zorder=6)
        handles.append(plt.Line2D([], [], marker="X", ls="", markerfacecolor="none", markeredgecolor="crimson",
                                  label="a warning that could change this verdict (why, in the report)"))
    drawn = ax.dataLim
    for axis, values, setter, set_limits, auto, span in (
            (result.request.x, result.xs, ax.set_xscale, ax.set_xlim, ax.get_autoscalex_on(), drawn.intervalx),
            (result.request.y, result.ys, ax.set_yscale, ax.set_ylim, ax.get_autoscaley_on(), drawn.intervaly)):
        name, options = _scale(axis.log, values)
        setter(name, **options)
        # the plane scanned, widened to whatever is drawn beyond it, never clipped; an axis a branch set is kept (FI-01:
        # with nothing shaded, contoured or banded, Matplotlib's default 0–1 had been shown)
        low, high = min(values), max(values)
        if np.all(np.isfinite(span)) and span[0] <= span[1]:
            low, high = min(low, span[0]), max(high, span[1])
        if auto and low < high:
            set_limits(low, high)
    ax.set(xlabel=_label(result, result.request.x.parameter), ylabel=_label(result, result.request.y.parameter),
           title=title or result.request.model_class.name)
    if handles:
        ax.legend(handles=handles, fontsize=7, loc="best")
    else:                                    # said, never an allowed region drawn in its place (FI-01)
        ax.text(0.5, 0.5, "nothing to draw in this range: no exclusion, no thermal contour and no fit\n"
                "(every scanned point is in the report)", transform=ax.transAxes, ha="center", va="center",
                fontsize=9, color="0.35")
    fig.tight_layout()
    from adroit.evidence.bindings import write_figure    # its digest kept for the report's binding
    write_figure(fig, path, 120)
    plt.close(fig)
    return path


def _scale(log: bool, values) -> tuple[str, dict]:
    """(scale, its options): "log" for a log axis of positive values; for one of negative values (a negative portal
    coupling: G12's live check L3) "symlog", logarithmic in |value| down to the smallest; else "linear"."""
    if not log:
        return "linear", {}
    if min(values) > 0:
        return "log", {}
    return "symlog", {"linthresh": min(abs(v) for v in values if v) or 1.0}



def _why_held(crossing, assessment) -> str:
    """Why a point excluded at the reference halo is not itself "excluded", in the plane's legend: the halo region
    where its exclusion is not established throughout it; else the equation of state's band where the point is
    EOS-sensitive (excluded at the nominal root, not at every table's); else another open check, named in the report.
    (A single label had said "not established throughout the halo region" for every such point, also for points
    excluded throughout it and held by the equation of state: the B − L example's six.)"""
    if assessment.regional.state not in ("excluded_throughout", "one_halo"):
        return "excluded at the central SHM, not established throughout the halo region"
    if any(str(p).startswith("EOS-sensitive") for p in (crossing.pending or [])):
        return "excluded at the nominal equation of state, not with every table of its band"
    return "excluded at the reference halo, held by another open check (see the report)"


def _limit_for_model(evaluation) -> tuple[float | None, tuple[float, float] | None] | None:
    """The 95% limit a saved point's own σ is compared with, in the same convention as its saved comparison (1.0.1,
    the independent audits' V1-04 and F1-03): (a single limit, or None; the limit's range, or None).

    - No deciding channel: the saved limit.
    - A single ratio: σ ÷ that ratio. With both nucleons coupling against a module validated for one kind, that is
      L/F (F the module's rate ratio, ``ChannelOutcome.rate_factor``). (A point saved before 1.0.1 stored σ × F with
      the ratio σF/L, so this gives its saved L.)
    - A two-limit interference band [r_low, r_high]: no single limit (no one end decides a straddling band), only its
      range [σ/r_high, σ/r_low], open-ended above (∞) where r_low = 0, i.e. where the couplings can cancel.

    So a point is drawn above its limit when its comparison excludes it, below when it allows it, and inside its range
    when the band leaves it undecided. None where nothing was compared."""
    channel = next((c for c in evaluation.dd_channels if c.kind == evaluation.dd_kind and c.ratio), None)
    sigma = evaluation.dd_sigma_cm2
    if channel is None or not sigma or sigma <= 0:
        return (evaluation.dd_limit_cm2, None) if evaluation.dd_limit_cm2 is not None else None
    if channel.ratio_band is not None and channel.rate_factor is None:   # an interference band, not V1-03's margin
        low, high = channel.ratio_band
        if high > 0:
            return None, (sigma / high, sigma / low if low > 0 else math.inf)
    return sigma / channel.ratio, None


def direct_detection_saved(verdict: Verdict, path: Path, title: str = "Direct detection along the thermal-relic "
                                                                       "contour (saved)") -> Path | None:
    """Direct detection along the relic contour from saved evaluations only (the stacked audit's S18-11): each
    converged contour point's saved σ and the 95% limit of its saved comparison (``_limit_for_model``); nothing is
    evaluated and no current limit table is read. A point saved without its evaluation is left out; with none, there
    is no figure. A new Constrain a model study draws through this too (``direct_detection``; F1-02)."""
    saved = sorted(((c, c.evaluation) for c in verdict.crossings if c.kind == "contour" and c.converged
                    and c.evaluation is not None and c.evaluation.dd_kind in ("SI", "SD-proton", "SD-neutron")),
                   key=lambda pair: pair[0].point.m_chi)
    if not saved:
        return None
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    kind = saved[0][1].dd_kind
    fig, ax = plt.subplots(figsize=(7, 5))
    rows = [(c.point.m_chi, _limit_for_model(e)) for c, e in saved]
    single = [(m, b[0]) for m, b in rows if b is not None and b[0] is not None]
    if single:
        ax.plot([m for m, _ in single], [v for _, v in single], color="tab:blue", marker=".",
                label="95% limit for the model's own couplings (σ ÷ its saved comparison ratio)")
    banded = [(m, b[1]) for m, b in rows if b is not None and b[1] is not None]
    if banded:
        tops = [lo * 1e3 if math.isinf(hi) else hi for _, (lo, hi) in banded]
        ax.vlines([m for m, _ in banded], [lo for _, (lo, _) in banded], tops, color="tab:blue", alpha=0.45, lw=2.2,
                  label="the limit's range over proton–neutron interference (undecided where it crosses the point)")
        open_ = [(m, top) for (m, (_, hi)), top in zip(banded, tops) if math.isinf(hi)]
        if open_:
            ax.scatter([m for m, _ in open_], [top for _, top in open_], marker="^", color="tab:blue", alpha=0.6,
                       label="open-ended: the couplings can cancel", zorder=4)
    ax.scatter([c.point.m_chi for c, _ in saved], [e.dd_sigma_cm2 for _, e in saved],
               c=[STATUS.get(c.status, "grey") for c, _ in saved], edgecolor="black", linewidths=0.4, s=24,
               label="the model on its relic contour", zorder=5)
    ax.set(xscale="log", yscale="log", xlabel="dark matter mass m_χ (GeV)",
           ylabel=f"σ_{kind} per nucleon (cm²)", title=title)
    ax.legend(fontsize=8)
    fig.tight_layout()
    from adroit.evidence.bindings import write_figure    # its digest kept for the report's binding
    write_figure(fig, path, 120)
    plt.close(fig)
    return path


def direct_detection(result: ScanResult, verdict: Verdict, path: Path) -> Path | None:
    """The model's cross-section along the relic contour against its limits. Where the thermal points carry their
    comparisons (every new study), each is drawn against its own comparison's limit, in the same convention
    (``direct_detection_saved``; the follow-up audit's F1-02: the pure-nucleon limit had been drawn against a mixed
    spin-dependent point's own σ, an excluded point below its curve). Otherwise (a study saved before its points kept
    their comparisons), against the limits for a pure coupling of the kind, labelled as such and not as the model's
    own boundary: where both nucleons couple, the point's comparison is not drawn (the repairs audit's RA-05)."""
    if any(c.kind == "contour" and c.converged and c.evaluation is not None for c in verdict.crossings):
        return direct_detection_saved(verdict, path, "Direct detection along the thermal-relic contour")
    kind = next((p.dd_kind for p in result.points if p.dd_kind in ("SI", "SD-proton", "SD-neutron")), None)
    crossings = [c for c in verdict.crossings if c.kind == "contour" and c.converged]
    if kind is None or not crossings:
        return None
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cls = result.request.model_class
    pts = sorted((c.point for c in crossings), key=lambda p: p.m_chi)
    sig = [cls.dd(p)[1] for p in pts]
    grid, best, _ = limits.table(kind)
    fig, ax = plt.subplots(figsize=(7, 5))
    finite = np.isfinite(best)
    ax.plot(np.array(grid)[finite], np.array(best)[finite], color="tab:blue",
            linestyle="--", label=f"native 90% validated envelope, for a pure {kind} coupling")
    masses = sorted(set(p.m_chi for p in pts) | set(p.point.m_chi for p in result.points))
    pairs = [(m, limits.at95(kind, m).value) for m in masses]
    pairs = [(m, v) for m, v in pairs if v is not None]
    if pairs:
        ax.plot([m for m, _ in pairs], [v for _, v in pairs], color="tab:blue", marker=".",
                label=f"95% limit for a pure {kind} coupling (not this model's comparison where both nucleons "
                      "couple; see the report)")
    colours = [STATUS[c.status] for c in sorted(crossings, key=lambda c: c.point.m_chi)]
    ax.scatter([p.m_chi for p in pts], sig, c=colours, edgecolor="black", linewidths=0.4, s=24,
               label="the model on its relic contour", zorder=5)
    ax.set(xscale="log", yscale="log", xlabel="dark matter mass m_χ (GeV)",
           ylabel=f"σ_{kind} per nucleon (cm²)",
           title="Direct detection along the relic contour (pure-coupling limits)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    from adroit.evidence.bindings import write_figure    # its digest kept for the report's binding
    write_figure(fig, path, 120)
    plt.close(fig)
    return path
