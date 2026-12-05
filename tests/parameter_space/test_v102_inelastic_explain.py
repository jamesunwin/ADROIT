"""SM-01 (1.0.2, 2026-11-30): the inelastic dark photon in Explain a signal. Its scattering is χ₁N → χ₂N with
δ = Δ m₁; its engine had no splitting, and the physical fit predicted the elastic dark photon's recoils, so the model
was refused for Explain a signal. The engine now gives δ (``mass_splitting_kev``) and the physical prediction uses it."""
from __future__ import annotations

import pytest

from adroit.experiments import registry
from adroit.parameter_space import benchmarks
from adroit.parameter_space.library import entry
from adroit.parameter_space.physical_fit import predict, splitting_kev

ENTRY = entry("inelastic_dark_photon")


def _at(m_chi: float, delta_kev: float):
    """The benchmark's point at ``m_chi`` (m_A′ = 3m_χ₁, as at the benchmark) with the splitting ``delta_kev``."""
    return ENTRY.point.model_copy(update={"m_chi": m_chi, "m_med": 3 * m_chi, "g_l": delta_kev / (m_chi * 1e6)})


def test_the_engine_gives_its_splitting_in_kev() -> None:
    assert splitting_kev(ENTRY.model_class, ENTRY.point) == pytest.approx(0.1 * 5.0 * 1e6)      # Δ m₁: 0.5 GeV
    assert splitting_kev(entry("dark_photon_dirac").model_class, entry("dark_photon_dirac").point) == 0.0   # elastic


@pytest.mark.parametrize("detector", ["CDMS II Si (2013)", "CDMS II Ge (2009)"])
def test_the_benchmark_s_splitting_is_beyond_every_detector_s_reach(detector) -> None:
    """At the benchmark, δ = 0.5 GeV: no recoil can supply it, so the prediction is zero events, where the elastic
    dark photon's had been predicted."""
    assert predict(ENTRY.model_class, ENTRY.point, registry.load_module(detector), 0.5).signal_events == 0.0


@pytest.mark.parametrize("detector", ["CDMS II Si (2013)", "CDMS II Ge (2009)"])
def test_a_splitting_of_tens_of_kev_gives_fewer_recoils_than_the_elastic_and_none_beyond_reach(detector) -> None:
    """δ = 0 is the elastic rate; tens of keV give fewer recoils, falling with δ; the prediction is not the elastic
    one (which it had been, whatever δ)."""
    module = registry.load_module(detector)
    events = [predict(ENTRY.model_class, _at(100.0, d), module, 0.5).signal_events for d in (0.0, 20.0, 40.0, 5e5)]
    assert events[0] > events[1] > events[2] >= 0.0 and events[3] == 0.0
    assert events[1] > 0.0


def test_explain_a_signal_no_longer_refuses_the_inelastic_dark_photon() -> None:
    typed = benchmarks.TYPED["inelastic_dark_photon"]
    assert not typed.unsupported and any("inelastic" in a for a in typed.assumptions)


# --- the auditor's owner-items audit (2026-12-01): OI-01 (severe) and OI-02 (high) ----------------------------------------

def test_a_fit_range_leaves_the_model_and_its_splitting_as_they_are() -> None:
    """OI-01: adding a physical fit range had made the inelastic dark photon the elastic one (splitting 0, a resolved
    fit with 0.068 events where none can be). The range is not the model: same engine, same splitting, and zero
    benchmark events through the actual fit."""
    from adroit.core.model_spec import PhysicalFitRange
    from adroit.parameter_space.classify import classify
    spec = ENTRY.benchmark_spec()
    ranged = spec.model_copy(update={"physical_fit": PhysicalFitRange(low=0.1, high=2.0)})
    engine, point, _ = classify(ranged)
    assert type(engine).__name__ == "InelasticDarkPhoton" and splitting_kev(engine, point) == pytest.approx(5e5)
    assert predict(engine, point, registry.load_module("CDMS II Si (2013)"), 0.5).signal_events == 0.0


@pytest.mark.parametrize("entry_id", [e.id for e in __import__("adroit.parameter_space.library",
                                                                fromlist=["ENTRIES"]).ENTRIES])
def test_every_standard_model_maps_the_same_with_a_fit_range(entry_id) -> None:
    """OI-01's Stage 3: with a range added, 11 mappings had been refused and the Dirac quintuplet had lost its
    splitting. Every standard entry now maps to the same engine and point."""
    from adroit.core.model_spec import PhysicalFitRange
    from adroit.parameter_space.classify import Unsupported, classify
    spec = entry(entry_id).benchmark_spec()

    def mapped(s):
        try:
            engine, point, _ = classify(s, generic_route=False)
            return type(engine).__name__, point.model_dump()
        except Unsupported as refusal:
            return "refused", str(refusal)
    assert mapped(spec.model_copy(update={"physical_fit": PhysicalFitRange(low=0.1, high=2.0)})) == mapped(spec)


def test_a_consistent_renaming_of_its_couplings_is_refused_never_computed_elastic() -> None:
    """OI-01: g_D renamed g_dark, in its coupling and its term, had been read by a general map as the elastic dark
    photon. It is now refused by name, saying how to name it; the genuine elastic dark photon is unchanged."""
    from adroit.parameter_space import standard_binding
    from adroit.parameter_space.classify import Unsupported, classify
    renamed = standard_binding._renamed(ENTRY.benchmark_spec(), {"g_D": "g_dark"})
    for model in (renamed, renamed.model_copy(update={"name": "mine"})):
        with pytest.raises(Unsupported, match="with its couplings renamed: name them as the library does"):
            classify(model)
    engine, _, _ = classify(entry("dark_photon_dirac").benchmark_spec())
    assert type(engine).__name__ == "DarkPhoton"


def _inelastic_spec(delta_kev: float, m_chi: float = 100.0):
    spec = ENTRY.benchmark_spec()
    fields = [f.model_copy(update={"mass_gev": m_chi}) if f.name == "chi" else
              f.model_copy(update={"mass_gev": 3 * m_chi}) if f.role.value == "mediator" else f for f in spec.fields]
    couplings = [c.model_copy(update={"value": delta_kev / (m_chi * 1e6)}) if c.name == "Delta" else c
                 for c in spec.couplings]
    return spec.model_copy(update={"fields": fields, "couplings": couplings})


@pytest.mark.parametrize("delta_kev", [0.0, 20.0, 40.0, 5e5])
def test_the_candidate_factory_and_the_direct_prediction_agree(delta_kev) -> None:
    """OI-02: the shared factory (Signal best fits, replay) had dropped the splitting, so an inelastic model was fitted
    with elastic recoils. Its candidates now carry the engine's splitting, and their spectra equal the prediction's."""
    from adroit.orchestrator import signal, user_models
    from adroit.parameter_space.classify import classify
    module = registry.load_module("CDMS II Ge (2009)")
    spec = _inelastic_spec(delta_kev) if delta_kev else _inelastic_spec(1e-9)
    [candidate] = user_models.candidates(spec, [100.0])
    engine, point, _ = classify(spec)
    assert candidate.splitting_kev == pytest.approx(splitting_kev(engine, point.model_copy(update={"m_chi": 100.0})))
    direct = predict(engine, point.model_copy(update={"m_chi": 100.0}), module, 0.5)
    from adroit.inference import signal_fit
    events, resolution = module.observations()
    seen = signal_fit.seen_events(module.signal_grid_kev(), signal._signal(module, candidate).density, resolution)
    assert seen == pytest.approx(direct.signal_events)


def test_a_replayed_reference_fit_keeps_the_splitting() -> None:
    """OI-02: a 100 GeV model with a 20 keV splitting replayed with elastic kinematics (0.0132 events at unit strength
    against the study's 0.0069). The replay now recomputes the study's own number."""
    from types import SimpleNamespace
    from adroit.evidence.replay import _signal_fit
    from adroit.inference import signal_fit
    from adroit.orchestrator import signal, single_idea, user_models
    module = registry.load_module("CDMS II Ge (2009)")
    spec = _inelastic_spec(20.0)
    [candidate] = user_models.candidates(spec, [100.0])
    events, resolution = module.observations()
    unit = signal_fit.seen_events(module.signal_grid_kev(), signal._signal(module, candidate).density, resolution)
    request = single_idea.SingleIdeaRequest(experiment="CDMS II Ge (2009)", spec=spec, masses_gev=[100.0])
    saved = SimpleNamespace(band=[SimpleNamespace(m_chi=100.0, reference_interaction=None, s_hat=0.0, z_local=0.0,
                                                  events_at_unit=unit)])
    expected, actual = _signal_fit("single_idea", saved, request.model_dump(mode="json"), 0)
    assert actual["events_at_unit"] == pytest.approx(expected["events_at_unit"]) and unit > 0
    elastic = signal._signal(module, candidate.model_copy(update={"splitting_kev": 0.0}))
    assert signal_fit.seen_events(module.signal_grid_kev(), elastic.density, resolution) > 1.5 * unit
