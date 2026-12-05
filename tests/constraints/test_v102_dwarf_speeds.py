"""OR-01 (1.0.2): each dwarf galaxy at its own stellar dispersion, a search's rate averaged per channel over its dwarfs
weighted by their J-factors; from a record a person has not verified yet, so the convention (one speed, 10 km/s) still
applies unless a run admits unverified records. Offline."""
from __future__ import annotations

import math

import pytest

from adroit.constraints import speeds
from adroit.constraints.speeds import DWARF_SPEED, FERMI_2015, averaged, dwarf_channels, dwarf_speeds


def p_wave(v: float) -> dict[str, float]:
    return {"bb": 3e-26 * (v / DWARF_SPEED) ** 2}


def s_wave(v: float, calls: list) -> dict[str, float]:
    calls.append(v)
    return {"bb": 2e-26, "tautau": 1e-27}


def test_the_record_is_unverified_so_the_convention_still_applies() -> None:
    from adroit.constraints import database
    assert not database.record(speeds.DISPERSION_RECORD).usable
    assert dwarf_speeds(FERMI_2015, unverified=False) is None
    stacked, recast, note = dwarf_channels(p_wave, unverified=False)
    assert stacked == recast == p_wave(DWARF_SPEED) and note == ""


def test_the_2015_dwarfs_each_at_their_own_speed_weighted_by_j() -> None:
    found = dwarf_speeds(FERMI_2015, unverified=True)
    assert len(found) == 15
    by = {name: (v, w) for name, v, w in found}
    assert by["Draco"][0] == pytest.approx(math.sqrt(6) * 9.1 / speeds.C_KM_S)
    assert by["Segue 1"][0] == pytest.approx(math.sqrt(6) * 3.7 / speeds.C_KM_S) and by["Segue 1"][1] == 10 ** 19.5
    mean = sum(w * (v / DWARF_SPEED) ** 2 for _, v, w in found) / sum(w for *_, w in found)
    assert averaged(p_wave, found)["bb"] == pytest.approx(3e-26 * mean)
    assert mean < 1                                       # the dwarfs are slower than the 10 km/s convention


def test_a_velocity_independent_rate_is_unchanged_each_speed_computed_once() -> None:
    calls: list = []
    found = dwarf_speeds(FERMI_2015, unverified=True)
    result = averaged(lambda v: s_wave(v, calls), found)
    assert result == pytest.approx({"bb": 2e-26, "tautau": 1e-27})
    assert len(calls) == len({v for _, v, _ in found}) == len(set(calls))        # every distinct speed, once


def test_a_rate_equal_at_both_ends_is_not_taken_as_constant() -> None:
    """The auditor's B34-06 (high): a rate equal at the slowest and fastest dwarf had been taken as velocity-independent
    (1, 10, 1 × 10⁻²⁶ at three speeds averaged to 1 × 10⁻²⁶, not 4 × 10⁻²⁶: a verdict flipped against a 2 × 10⁻²⁶
    limit)."""
    speeds_ = [("a", 1e-5, 1.0), ("b", 2e-5, 1.0), ("c", 3e-5, 1.0)]
    rate = {1e-5: 1e-26, 2e-5: 10e-26, 3e-5: 1e-26}
    assert averaged(lambda v: {"bb": rate[v]}, speeds_)["bb"] == pytest.approx(4e-26)


def test_the_average_is_said_as_an_approximation_for_both_searches() -> None:
    """The auditor's B34-09 (medium): the J-weighted rate keeps the total flux, not the product of the dwarfs' own
    likelihoods; it had been called exact for the 2015 combined analysis. Both uses are said as an approximation."""
    _, _, note = dwarf_channels(p_wave, unverified=True)
    assert note == speeds.approximation() and "an approximation" in note and "an unverified record" in note
    assert "an approximation for\nboth searches" in speeds.__doc__


def test_an_upper_limit_is_used_and_a_blank_dwarf_keeps_the_convention() -> None:
    table = {"Draco II": {"upper_limit": 5.9}, "Draco": 9.1}
    assert speeds._speed(table, "Draco II") == pytest.approx(math.sqrt(6) * 5.9 / speeds.C_KM_S)
    assert speeds._speed(table, "Tucana V") == pytest.approx(DWARF_SPEED)


def test_a_verified_dispersion_record_is_not_called_unverified(monkeypatch) -> None:
    """The auditor's B34R-02 (low): the note said "an unverified record" whatever the record's status. Verified, it keeps the
    approximation and says nothing of verification; unverified, it says so."""
    from types import SimpleNamespace
    from adroit.constraints import database
    real = database.record
    monkeypatch.setattr(database, "record", lambda rid: SimpleNamespace(usable=True)
                        if rid == speeds.DISPERSION_RECORD else real(rid))
    note = speeds.approximation()
    assert "an approximation" in note and "unverified" not in note
