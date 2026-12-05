"""The relative speeds of annihilating dark matter in the Sun and in dwarf galaxies: one definition, used by Track 1's
scan and Path 2's verdicts alike (the second addendum to the audit loop's cycle 3, AL3-33, 2026-11-16: the two had
used 10⁻³ and 10⁻⁴ for the Sun, 10⁻⁴ and 2 × 10⁻⁵ for dwarfs, so a p-wave rate in the Sun was 24 times its thermal
one in the scan, and 92 times Path 2's).

Two particles each with a Maxwellian of one-dimensional dispersion σ have a relative speed whose root mean square is
√6 σ. In the Sun, captured dark matter has thermalised at the core's temperature, σ² = T_c/m_χ; in a dwarf galaxy σ
is the stellar line-of-sight dispersion.

The dwarfs' speed is a convention, one value for every dwarf: σ = 10 km/s, so v_rel = √6 × 10 km/s = 8.2 × 10⁻⁵ c, a
fair single value for the classical dwarfs (their dispersions are about 6–12 km/s). The ultra-faint dwarfs are nearer
3–5 km/s: there a p-wave rate (∝ v²) would be several times smaller, and a Sommerfeld-enhanced one (∝ 1/v) larger. No
verdict seen depends on the choice (the owner's review, 2026-11-16).

Each dwarf at its own speed (OR-01, 1.0.2): ``dwarf_speeds`` gives each search's dwarfs at √6 σ_los from their measured
stellar dispersions (Simon 2019; an upper limit used as the value; a dwarf without one at the convention), weighted by
their J-factors, and ``dwarf_channels`` averages each search's rate per channel over them. That is an approximation for
both searches (``APPROXIMATION``; B34-09: it had been called exact for the 2015 analysis): it keeps the total flux, but
each analysis combines its dwarfs' own likelihoods, whose observations and sensitivities differ, so each dwarf's own
rate in its own term is exact, the average is not. It is said with every result that uses it. The values are a record a person has not yet verified (``dwarf-dispersions-2019``): until then the
convention applies, except in a run that admits unverified records, which says so.
"""

from __future__ import annotations

import math

C_KM_S = 299_792.458
SUN_CORE_TEMPERATURE_GEV = 1.57e7 * 8.617333262e-14      # 1.57 × 10⁷ K (the standard solar model's centre)
DWARF_DISPERSION_KM_S = 10.0                    # a convention (module docstring): classical 6–12, ultra-faint 3–5 km/s
DWARF_DISPERSION_RANGE_KM_S = (3.0, 12.0)       # the range the convention stands for, ultra-faint to classical
DWARF_SPEED = math.sqrt(6.0) * DWARF_DISPERSION_KM_S / C_KM_S   # 8.2 × 10⁻⁵


def sun_speed(m_dm_gev: float) -> float:
    """The relative speed (units of c) of dark matter of mass m thermalised in the Sun's core: √(6 T_c / m)."""
    return math.sqrt(6.0 * SUN_CORE_TEMPERATURE_GEV / m_dm_gev)


# --- each dwarf's own speed (OR-01, 1.0.2) -------------------------------------------------------------------------
DISPERSION_RECORD = "dwarf-dispersions-2019"      # Simon 2019's σ and the 2015 analysis's J (records.yaml), unverified
FERMI_2015, MCDANIEL_2024 = "fermi-2015", "mcdaniel-2024"


def _speed(table: dict, name: str) -> float:
    """√6 σ/c of a dwarf from the record's table: its σ, its upper limit where only that is given, else the
    convention (10 km/s)."""
    value = table.get(name)
    sigma = value.get("upper_limit") if isinstance(value, dict) else value
    return math.sqrt(6.0) * float(sigma if sigma is not None else DWARF_DISPERSION_KM_S) / C_KM_S


def dwarf_speeds(search: str, unverified: bool) -> list[tuple[str, float, float]] | None:
    """[(dwarf, relative speed, weight)] of a search's dwarfs, each at its own measured dispersion and weighted by its
    J-factor (the 2015 combined analysis's 15, by that paper's J; the 2024 recast's 42, by their own J priors); None
    where the record is not admitted (``searches.admits``: a person has not verified it and the run does not admit
    unverified records), so the convention applies, as before."""
    from adroit.constraints import database, searches
    record = database.record(DISPERSION_RECORD)
    if not (record.usable or unverified):
        return None
    try:
        data = database.data(DISPERSION_RECORD)
    except (OSError, ValueError, KeyError):              # its data not readable here: the convention, as before
        return None
    if not searches.admits(record, unverified):          # admitted, and so noted as a record the claim rests on
        return None
    table = data["dispersions_km_s"]
    if search == FERMI_2015:
        return [(name, _speed(table, name), 10.0 ** j) for name, j in data["fermi_2015_log10_j"].items()]
    try:
        from adroit.constraints.dwarf_likelihood import load
        dwarfs = load()
    except Exception:                                    # noqa: BLE001 - its recast is then undecided anyway
        return None
    names = data["mcdaniel_names"]
    return [(d.name, _speed(table, names.get(d.name, "")), 10.0 ** d.log10_j) for d in dwarfs]


APPROXIMATION = ("each dwarf at its own stellar dispersion (Simon 2019{status}), the rate averaged per channel "
                 "weighted by J: an approximation to the analysis's combination of its dwarfs' own likelihoods")


def approximation() -> str:
    """The approximation's note, with the dispersion record's status as it is (B34R-02: a verified record had been
    called unverified)."""
    from adroit.constraints import database
    return APPROXIMATION.format(status="" if database.record(DISPERSION_RECORD).usable else ", an unverified record")


def averaged(rate, speeds: list[tuple[str, float, float]], found: dict | None = None) -> dict[str, float]:
    """Per channel, Σ wᵢ ⟨σv⟩(vᵢ) / Σ wᵢ over the dwarfs (``rate``: speed → channels), the rate evaluated at every
    distinct speed, each once (``found``: speeds already evaluated, shared between searches). B34-06: a rate equal at
    the slowest and fastest dwarf had been taken as velocity-independent, though it may differ between them."""
    found = {} if found is None else found
    for v in sorted({v for _, v, _ in speeds}):
        if v not in found:
            found[v] = rate(v)
    total = sum(w for _, _, w in speeds)
    channels = set().union(*found.values())
    return {c: sum(w * found[v].get(c, 0.0) for _, v, w in speeds) / total for c in channels}


def dwarf_channels(rate, unverified: bool) -> tuple[dict[str, float], dict[str, float], str]:
    """(the 2015 stacked limit's channels, the 2024 recast's channels, a note): each search's rate at its own dwarfs'
    speeds where the dispersions' record is admitted, else at the convention (OR-01). ``rate``: speed → channels."""
    convention = None
    out, found, used = [], {}, False
    for search in (FERMI_2015, MCDANIEL_2024):
        speeds = dwarf_speeds(search, unverified)
        if speeds:
            out.append(averaged(rate, speeds, found))
            used = True
        else:
            convention = convention if convention is not None else rate(DWARF_SPEED)
            out.append(convention)
    return out[0], out[1], approximation() if used else ""
