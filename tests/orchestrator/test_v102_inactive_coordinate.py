"""OT-11 (1.0.2, 2026-11-27): Explain a signal checks that its fitted coupling changes the model before any fit or toy.
The owner's typed axial Z portal took the generic route, whose engine rebuilds the model from its stated couplings and
masses alone, so every fitted g_χ gave the same scattering, and every mass failed its fit after the background
simulations. Offline: no network, no provider call."""
from __future__ import annotations

import pytest

from adroit.orchestrator import single_idea
from adroit.parameter_space import library
from adroit.parameter_space.classify import classify
from adroit.parameter_space.portals.base import Nucleon

MASSES = [50.0, 200.0, 1000.0]


def _renamed_axial():
    """The axial Z portal edited away from the library entry's name: it takes the generic route (OB-11's note)."""
    return library.entry("z_portal_axial").benchmark_spec().model_copy(update={"name": "my_z_portal"})


def test_the_renamed_axial_z_portal_is_refused_before_any_fit(tmp_path, monkeypatch) -> None:
    spec = _renamed_axial()
    cls, point, _ = classify(spec)
    assert type(cls).__name__ == "GenericModel"
    why = single_idea.inactive_coordinate(cls, point, MASSES)
    assert why.startswith("the fitted coupling g_χ does not change this model's scattering")
    assert "Nothing was computed" in why

    def no_fit(*a, **k):                                  # nothing expensive may start
        raise AssertionError("the fit started")
    monkeypatch.setattr(single_idea, "_fitted", no_fit)
    request = single_idea.SingleIdeaRequest(experiment="CDMS II Si (2013)", spec=spec, masses_gev=MASSES, toys=200)
    result = single_idea._study(request, tmp_path)
    assert result.unsupported == why and result.level == "undetermined" and result.fit_quality == "not_computed"
    assert result.band == [] and "excluded" not in result.summary


@pytest.mark.parametrize("entry_id", ["dmwg_A1", "z_portal_axial"])
def test_a_library_engine_s_coupling_acts(entry_id) -> None:
    """Controls: DMWG's A1 and the axial Z portal as the library's entry (its ZPortal engine moves g_A)."""
    cls, point, _ = classify(library.entry(entry_id).benchmark_spec())
    assert single_idea.inactive_coordinate(cls, point, MASSES) == ""


def test_a_tied_model_s_coupling_acts_through_its_ties() -> None:
    spec = library.entry("dmwg_A1").benchmark_spec()
    cls, point, _ = classify(spec)
    with single_idea._ties_of(spec) as ties:             # as the study holds them (``run``)
        assert single_idea.inactive_coordinate(cls, point, MASSES, ties) == ""


class _Fixture:
    """An engine whose scattering is given: zero everywhere, or one the coupling scales."""

    def __init__(self, scaled: bool, zero: bool = False) -> None:
        self.scaled, self.zero = scaled, zero

    def nucleon(self, p) -> Nucleon:
        if self.zero:
            return Nucleon(suppressed="momentum-suppressed")
        return Nucleon(c1_p=1e-8 * (p.g_chi ** 2 if self.scaled else 1.0))


def test_a_genuine_zero_is_not_called_an_inactive_coupling_and_one_changed_probe_is_enough() -> None:
    from adroit.parameter_space.classes import Point
    point = Point(m_chi=100.0, m_med=1000.0, g_chi=0.3)
    assert single_idea.inactive_coordinate(_Fixture(scaled=False, zero=True), point, MASSES) == ""
    assert single_idea.inactive_coordinate(_Fixture(scaled=True), point, MASSES) == ""
    assert single_idea.inactive_coordinate(_Fixture(scaled=False), point, MASSES) != ""


class _ActiveBetween:
    """The auditor's B1-05 engine: the coupling acts only between 120 and 180 GeV."""

    def nucleon(self, p) -> Nucleon:
        return Nucleon(c1_p=1e-8 * (p.g_chi if 120.0 < p.m_chi < 180.0 else 1.0))


def test_a_coupling_active_only_at_one_requested_mass_is_not_refused() -> None:
    """B1-05 (1.0.2): only three of the requested masses had been probed (50, 200 and 1000 of 50–1000), so a coupling
    acting at 150 GeV alone was refused before any fit. Every requested mass is probed now."""
    from adroit.parameter_space.classes import Point
    point = Point(m_chi=100.0, m_med=1000.0, g_chi=0.3)
    assert single_idea.inactive_coordinate(_ActiveBetween(), point, [50.0, 150.0, 200.0, 500.0, 1000.0]) == ""
    assert single_idea.inactive_coordinate(_ActiveBetween(), point, [50.0, 200.0, 500.0, 1000.0]) != ""
