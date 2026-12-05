"""A plain-language summary at the head of the "Explain a signal" report (the owner, 2026-11-19: "the writing in the
reports is very dense and hard to understand"; the deferred list OB-09).

Every sentence is read from the result's own fields: nothing is computed here, and the detailed report below the
summary is unchanged. Whether a fit explains the signal is said from the study's own assessment (``fit_quality``,
over every fit it evaluated: the sampled masses, the refined points where the relic density is right and the
equation-of-state refits), never from the absence of a row; what each sampled or refined point shows is then said as
of that point (the auditor's audit of 2026-11-19, MF-06). The Constrain-a-model and Signal-best-fits reports open the same
way (``track1``, ``signal``: 1.0.2, OB-09), and every report closes with the terms it uses, defined (``terms``).
"""
from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from adroit.orchestrator.single_idea import SingleIdeaResult

# what each state of a fit (``single_idea._fit_state``) means, said plainly, in the order they are given
FIT_PLAIN = {
    "eligible": "matches the events at least 1σ better than background alone",
    "below": "is less than 1σ better than background alone",
    "edge": "runs to the edge of {param}'s allowed range",
    "unresolved": "does not settle",
    "unidentifiable": "cannot pin {param} down",
    "no_statistic": "gives no usable fit statistic",
}

# the study's own assessment of its fits (``SingleIdeaResult.fit_quality``, ``single_idea._fit_verdict``), said plainly
FIT_LEAD = {
    "fits": "at least one fit meets the anomaly-fit criterion, at least 1σ better than background alone",
    "no_fit": "no fit meets the anomaly-fit criterion: every one is less than 1σ better than background alone",
    "undetermined": "whether any fit meets the anomaly-fit criterion (at least 1σ better than background alone) is not "
                    "established",
}

# what each headline level (``single_idea.LEVELS``) means, said plainly
LEVEL_PLAIN = {
    "no_fit": "No fit meets the anomaly-fit criterion, so by that criterion the model does not explain the signal.",
    "viable": "A point where the model has the observed relic density fits the signal and passes every applicable "
              "search.",
    "viable_pending": "A point where the model has the observed relic density fits the signal; some searches are still "
                      "undecided there.",
    "excluded": "Every point where the model has the observed relic density and fits the signal is excluded by another "
                "search.",
    "no_thermal": "No point where the model fits the signal was resolved at the observed relic density among the masses "
                  "searched; features between them are not ruled out.",
    "undetermined": "Whether the model explains the signal is not yet decided.",
}


def mass(value: float) -> str:
    """A mass in GeV to three significant figures, without an exponent: 1000, 84.4, 7.12."""
    return f"{float(f'{value:.3g}'):g}"


def masses(values: list[float], picked: list[int]) -> str:
    """The rows ``picked`` (positions in ``values``, the masses in the order the result holds them) said as runs of
    neighbouring rows: "5–59.3 GeV (8 masses)" for a run whose masses rise, "120 and 171 GeV", "84.4 GeV and 243–1000
    GeV (5 masses)". A run whose masses do not rise strictly (unsorted or repeated) is said mass by mass, never as an
    interval, and a mass held by several of the rows picked is said once with their number: "10 GeV (2 points)"
    (the auditor's audit of 2026-11-19, MF-08: rows had been picked by their mass's value, not by their position)."""
    runs: list[list[int]] = []
    for i in sorted(picked):
        if runs and runs[-1][-1] == i - 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    parts: list[str] = []
    for run in runs:
        v = [values[i] for i in run]
        if len(v) > 1 and all(a < b for a, b in zip(v, v[1:])):
            parts.append(f"{mass(v[0])} and {mass(v[1])} GeV" if len(v) == 2 else
                         f"{mass(v[0])}–{mass(v[-1])} GeV ({len(v)} masses)")
        else:
            parts += [f"{mass(x)} GeV" for x in v]
    said = [part if n == 1 else f"{part} ({n} points)" for part, n in Counter(parts).items()]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


def _count(n: int, rows: list) -> str:
    """"n masses", or "n points" where some of ``rows`` share a mass (MF-08)."""
    distinct = len({b.m_chi for b in rows}) == len(rows)
    return f"{n} {'mass' if distinct else 'point'}{'' if n == 1 else ('es' if distinct else 's')}"


def _signal(result: "SingleIdeaResult") -> str:
    best = max(result.band, key=lambda b: b.z_local)
    if best.z_local <= 0:
        return ("**The signal.** With its size left free, the model's signal fits the events no better than "
                "background alone at any of the masses tried.")
    n = len({b.m_chi for b in result.band})
    # a promoted study's value is bounded by its parent's (``single_idea._fitted``; MF-07)
    scope = (f"Its significance is {result.global_z:.1f}σ: the smaller of this study's own, over its {n} masses, and "
             "that of the library-wide search it was promoted from, which allows for everything that search tried."
             if result.request.parent_global_z is not None else
             f"Allowing for the {n} masses tried, its significance is {result.global_z:.1f}σ: a measure of how "
             "unlikely background alone is to give an excess this large at any of them.")
    return (f"**The signal.** With its size left free, the model's signal matches the events best at "
            f"m_χ = {mass(best.m_chi)} GeV. {scope}")


def _clauses(rows: list, param: str) -> list[str]:
    """What each state of the fits in ``rows`` shows, at the masses that show it (``FIT_PLAIN``, ``masses``)."""
    from adroit.orchestrator.single_idea import _fit_state
    values = [b.m_chi for b in rows]
    groups: dict[str, list[int]] = {}
    for i, b in enumerate(rows):
        groups.setdefault(_fit_state(b), []).append(i)
    return [f"{FIT_PLAIN[state].format(param=param)} at {masses(values, groups[state])}"
            for state in FIT_PLAIN if state in groups]


def _couplings(result: "SingleIdeaResult") -> str:
    """The study's own assessment of its fits (``FIT_LEAD``; none said for an older result without one), then what the
    fit shows at the sampled masses and at the refined points the assessment also counts (``single_idea._fits``: the
    certified relic points, and the equation-of-state tables' refits)."""
    from adroit.orchestrator.single_idea import _certified
    param = result.band[0].fitted_parameter
    lead = FIT_LEAD.get(result.fit_quality, "")
    text = (f"**The model's own couplings** ({param} varied within its allowed range, the rest fixed): "
            + (f"{lead}. " if lead else "") + "At the sampled masses, the fit "
            + "; it ".join(_clauses(result.band, param)) + ".")
    refined = [*(t for t in result.thermal if _certified(t)), *(b for rows in result.eos_thermal.values() for b in rows)]
    if refined:
        text += (" At the refined points where the relic density is right, it "
                 + "; it ".join(_clauses(refined, param)) + ".")
    return text


def _searches(result: "SingleIdeaResult") -> str:
    points = [b for b in result.band if b.point is not None]
    if not points:
        return ""
    excluded = [b for b in points if b.status == "excluded"]
    allowed = [b for b in points if b.status == "viable"]
    undecided = [b for b in points if b.status not in ("excluded", "viable")]
    by = sorted({name for b in excluded for name in b.excluded_by})
    text = (f"**The other searches.** Of the {_count(len(points), points)} with a model point, "
            + (f"{len(excluded)} {'is' if len(excluded) == 1 else 'are'} excluded, by {', '.join(by)}; "
               if excluded else "none is excluded; ")
            + f"{len(undecided) or 'none'} {'is' if len(undecided) == 1 else 'are'} undecided; "
            + (f"{len(allowed)} {'is' if len(allowed) == 1 else 'are'} allowed." if allowed else "none is allowed."))
    reasons = Counter(name for b in undecided for name in {r.split(":", 1)[0].strip() for r in b.pending if r})
    if reasons:
        text += " Most often undecided: " + ", ".join(f"{name} at {_count(n, points)}"
                                                      for name, n in reasons.most_common(3)) + "."
    return text


def _relic(result: "SingleIdeaResult") -> str:
    if result.thermal:
        statuses = Counter(b.status for b in result.thermal)
        n = len(result.thermal)
        return (f"**The relic density.** The model has the observed relic density at {n} point"
                f"{'' if n == 1 else 's'} of the band, at "
                f"{masses([b.m_chi for b in result.thermal], list(range(n)))}: "
                f"{statuses.get('excluded', 0)} excluded, {statuses.get('pending', 0)} undecided, "
                f"{statuses.get('viable', 0)} allowed.")
    none = "**The relic density.** No point where the relic density is right was resolved among the masses searched"
    tables = {name: points for name, points in (getattr(result, "eos_thermal", None) or {}).items() if points}
    if tables:                                    # a table's point alone: named as the table's (MF-13)
        found = "; ".join(f"the {name} table's at {masses([b.m_chi for b in pts], list(range(len(pts))))} ("
                          + ", ".join(sorted({b.status or 'undecided' for b in pts})) + ")"
                          for name, pts in tables.items())
        return ("**The relic density.** With the nominal equation of state, no point where the relic density is right "
                f"was resolved among the masses searched. An equation-of-state table has one: {found}; it depends on "
                "the equation of state, so the conclusion stays undecided on it.")
    if result.thermal_pending:                    # reasons of several kinds, not a count of calculations (MF-06)
        n = len(result.thermal_pending)
        return f"{none}; section 1 lists {n} open item{'' if n == 1 else 's'} that bear on it."
    return f"{none}; features between the sampled masses are not ruled out."


def single_idea(result: "SingleIdeaResult") -> list[str]:
    """The report's "In brief" section, or [] where the study has no fitted band."""
    if not result.band:
        return []
    lines = ["## In brief", "", f"- {_signal(result)}"]
    if result.unsupported:
        lines.append(f"- **The model's own couplings** were not fitted: {result.unsupported}.")
    elif any(b.point is not None or b.physical_fit is not None for b in result.band):
        lines.append(f"- {_couplings(result)}")
        searches = _searches(result)
        lines += [f"- {searches}"] if searches else []
        lines.append(f"- {_relic(result)}")
    level = LEVEL_PLAIN.get(result.level, "")
    if level:
        lines.append(f"- **Overall.** {level}" + (f" The headline's reason: {result.summary}." if result.summary else ""))
    return lines + [""]


def _tally(group: list) -> str:
    n = Counter(c.status for c in group)
    return f"{n.get('viable', 0)} allowed by every applicable search, {n.get('excluded', 0)} excluded, " \
           f"{n.get('pending', 0)} undecided"


def track1(result) -> list[str]:
    """The Constrain-a-model report's "In brief" (OB-09), read from its verdict: the headline in its own words
    (``track1.level_label``); the refined points with the observed relic density, counted apart from the theory band's
    unrooted points as the headline counts them (the auditor's OI-06); what excludes them, and what leaves them undecided, by
    the points it applies to, each kind of reason once per point (OI-07); [] where the plane could not be scanned."""
    if result.unsupported:
        return []
    from adroit.orchestrator.track1 import level_label
    v, s = result.verdict, result.scan
    x, y = s.request.x.parameter, s.request.y.parameter
    lines = ["## In brief", "", f"- **{level_label(v)}** on the plane scanned ({x} against {y})."]
    found = v.crossings
    roots = [c for c in found if c.kind != "theory_band"]
    band = [c for c in found if c.kind == "theory_band"]
    if roots:
        n = len(roots)
        lines.append(f"- **The relic density.** The model has the observed relic density at {n} refined point"
                     f"{'' if n == 1 else 's'} on the plane: {_tally(roots)}.")
    else:
        lines.append("- **The relic density.** No refined point with the observed relic density was found on the plane "
                     "scanned.")
    if band:
        k = len(band)
        lines.append(f"- **The theory band.** {k} further grid point{' lies' if k == 1 else 's lie'} within the relic "
                     f"density's theory band, unrooted (not refined to the observed value): {_tally(band)}.")
    if found:
        n = len(found)
        by = Counter(name for c in found for name in set(c.excluded_by))
        if by:
            lines.append("- **What excludes them.** " + ", ".join(f"{name} ({k} of {n} point{'' if n == 1 else 's'})"
                                                                 for name, k in by.most_common(3)) + ".")
        kinds = Counter(kind for c in found if c.status == "pending"
                        for kind in {r.split(":", 1)[0].strip() for r in c.pending if r})
        if kinds:
            lines.append("- **Most often undecided.** " + ", ".join(f"{kind} ({k} of {n} point{'' if n == 1 else 's'})"
                                                                    for kind, k in kinds.most_common(3)) + ".")
    if v.unresolved:
        k = len(v.unresolved)
        lines.append(f"- **Still open.** {k} item{'' if k == 1 else 's'} on whether the plane's thermal points were "
                     "all found, listed in section 2.")
    return lines + [""]


def _nulls(result, best) -> str:
    """What the null searches establish about the best-ranked candidate (the auditor's OI-05: an agreement p had been stated
    where no null search was compared)."""
    combo = next((c for c in getattr(result, "combinations", []) if c.label == best.label), None)
    limits = dict(getattr(combo, "null_limits", {}) or {})
    left = sorted((getattr(combo, "omitted_nulls", {}) or {}))
    deaf = sorted((getattr(combo, "insensitive_nulls", {}) or {}))
    if best.null_coverage == "not_requested":
        return "No null search was requested, so its agreement with them is not tested."
    if not limits:
        return ("None of the null searches constrains it" + (f" ({', '.join(deaf)} cannot)" if deaf else "")
                + ", so its agreement with them is not tested." if best.null_coverage == "complete" else
                "Its agreement with the null searches is not established: none could be compared"
                + (f" ({', '.join(left)})" if left else "") + ".")
    said = (f"Its agreement with the null searches compared ({', '.join(sorted(limits))}) has p = {best.p_pg:.2f} "
            "(high is good)")
    if left:
        said += f"; left out: {', '.join(left)}"
    return said + "."


def signal(result) -> list[str]:
    """The Signal-best-fits report's "In brief" (OB-09), read from its result: the global significance over the widest
    scope searched, as the detailed text and the page lead with it, the fixed scan's own labelled as such (the auditor's
    OI-04); the best-ranked candidate, or background alone, said as the AIC ranking establishes it, and the null
    searches only as far as they were compared (OI-05); and what is still pending."""
    from adroit.inference.dm_tournament import INDISTINGUISHABLE_DAIC, NULL
    from adroit.orchestrator.signal import significance_parts
    if result.global_p_closed_form is not None:
        z, p = f"{result.global_z:.2f}σ", f"p = {result.global_p_closed_form:.2g}"
    else:
        z, p = significance_parts(result.global_z, result.global_p_toys, result.global_toys,
                                  result.global_p_interval, ".2g")
    search, scan = getattr(result, "agent_search", None), getattr(result, "halo_scan", None)
    widest = search if search is not None else scan
    if widest is not None:
        where = ("everything searched and tried, the agent-led search's variants included" if search is not None else
                 "every candidate at every halo model compared (" + ", ".join(r.label for r in scan.runs) + ")")
        zw, pw = significance_parts(widest.global_z, widest.global_p_toys, widest.global_toys,
                                    widest.global_p_interval, ".2g")
        excess = (f"- **The excess.** Corrected for {where} (the global significance): {zw} ({pw}). Over the fixed "
                  f"scan's own {len(result.fits)} candidates alone, which are ranked below: {z} ({p}); its largest "
                  f"local excess is {result.max_local_z:.2f}σ.")
    else:
        excess = (f"- **The excess.** The largest local excess among the {len(result.fits)} candidates tried is "
                  f"{result.max_local_z:.2f}σ; corrected for every candidate tried (the global significance), {z} "
                  f"({p}).")
    lines = ["## In brief", "", excess]
    t = result.tournament
    if t.ranking and t.ranking[0].label == NULL:
        lines.append("- **The ranking.** Background alone ranks first: once each candidate's free parameter is "
                     "penalised (AIC), no candidate is preferred to no signal.")
    elif t.ranking:
        best = t.ranking[0]
        others = [c for c in t.indistinguishable if c not in (best.label, NULL)]
        lines.append(f"- **The ranking.** {best.label} ranks first (its signal fit {best.z_signal:.2f}σ). "
                     f"{_nulls(result, best)} "
                     + (f"{len(others)} other candidate{'' if len(others) == 1 else 's'} {'has' if len(others) == 1 else 'have'} "
                        f"comparable statistical support (ΔAIC ≤ {INDISTINGUISHABLE_DAIC:g})." if others else
                        "No other candidate has comparable statistical support."))
    if result.candidate_failures:
        k = len(result.candidate_failures)
        lines.append(f"- **Still pending.** {k} candidate calculation{'' if k == 1 else 's'}, listed below the table.")
    return lines + [""]


def terms(text: str) -> list[str]:
    """The report's "Terms used": each glossary term (``core.glossary``) that ``text`` uses, defined (OB-09: the
    reports had used terms without a meaning); [] where it uses none."""
    from adroit.core.glossary import GLOSSARY
    used = [k for k in GLOSSARY if k.lower() in text.lower()]
    if not used:
        return []
    return ["", "## Terms used", ""] + [f"- **{k}**: {GLOSSARY[k]}." for k in used]
