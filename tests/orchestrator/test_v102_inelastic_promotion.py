"""OB-12 (1.0.2, the owner's choice of 2026-12-01): an isoscalar inelastic O1 candidate is promoted to a pseudo-Dirac χ
with a Z′ coupled to baryon number, on the generic route, which now gives an inelastic-only model its splitting and
the off-diagonal vertex's nucleon couplings; any other inelastic candidate is refused with why."""
from __future__ import annotations

from pathlib import Path

import pytest

from adroit.core.model_spec import ModelSpec
from adroit.experiments import registry
from adroit.orchestrator import promote, signal, user_models
from adroit.parameter_space import simplified
from adroit.parameter_space.classify import classify
from adroit.parameter_space.physical_fit import predict, splitting_kev


def _candidate(card="O1", isospin="s", delta=350.0, mass=1000.0, **extra):
    return signal.Candidate(label=f"{card}{isospin}@{mass:g},d={delta:g}", card_id=card, isospin=isospin,
                            mass_gev=mass, splitting_kev=delta, **extra)


def test_the_completion_is_inelastic_with_the_candidate_s_splitting_and_an_isoscalar_o1() -> None:
    engine, point, _ = classify(simplified.inelastic_model(1000.0, 350.0))
    assert type(engine).__name__ == "GenericModel" and engine.scattering(point).route == "inelastic"
    assert engine.mass_splitting_kev(point) == pytest.approx(350.0, rel=1e-9)
    [o1] = engine.interaction(point).coefficients
    assert o1.operator == 1 and o1.proton == pytest.approx(o1.neutron, rel=1e-12)
    assert o1.proton == pytest.approx(-1.0 * 0.25 * 3 / 1000.0 ** 2, rel=1e-9)      # g_χ · 3g_q / m_Z′²


def test_the_off_diagonal_couplings_are_the_dirac_limit_s() -> None:
    """The normalisation: the inelastic vertex's c₁ equals the same model's elastic Dirac current with the Majorana
    mass removed (to leading order in δ, χ₁N → χ₂N is the Dirac scattering); no factor of 2 or phase is lost."""
    spec = simplified.inelastic_model(1000.0, 350.0)
    dirac = spec.model_copy(update={"terms": [t for t in spec.terms if t.coupling != "-d/2"],
                                    "couplings": [c for c in spec.couplings if c.name != "d"]})
    engine, point, _ = classify(dirac)
    elastic = engine.scattering(point).nucleon
    [o1] = classify(spec)[0].interaction(classify(spec)[1]).coefficients
    assert o1.proton == pytest.approx(elastic.c1_p_odd, rel=1e-9) and o1.neutron == pytest.approx(elastic.c1_n_odd)


def test_promotion_offers_it_for_an_isoscalar_inelastic_o1_only() -> None:
    [(origin, spec)] = promote.models_for(None, _candidate())
    assert origin == promote.INELASTIC_ORIGIN and isinstance(spec, ModelSpec)
    assert promote.completion_refusal(_candidate()) == ""
    for refused, words in ((_candidate(isospin="v"), "isovector couplings"), (_candidate(card="O4"), "O4"),
                           (_candidate(values={"c1p": 2.0}), "isoscalar couplings")):
        assert promote.models_for(None, refused) == []
        assert words in promote.completion_refusal(refused)


@pytest.mark.parametrize("detector", ["CDMS II Ge (2009)", "CDMS II Si (2013)"])
def test_its_prediction_falls_with_the_splitting_and_vanishes_beyond_reach(detector) -> None:
    module = registry.load_module(detector)

    def events(delta):
        engine, point, _ = classify(simplified.inelastic_model(100.0, delta, m_med=300.0))
        assert splitting_kev(engine, point) == pytest.approx(delta, rel=1e-4)
        return predict(engine, point, module, 0.5).signal_events
    small, mid, far = events(1.0), events(20.0), events(400.0)
    assert small > mid > 0.0 and far == 0.0


def test_its_candidates_carry_the_splitting() -> None:
    [c] = user_models.candidates(simplified.inelastic_model(100.0, 20.0, m_med=300.0), [100.0])
    assert c.splitting_kev == pytest.approx(20.0, rel=1e-6)


@pytest.mark.parametrize("mass", [1000.0, 4000.0])
def test_the_owner_s_candidates_get_a_fit_with_their_relic_left_undecided(mass) -> None:
    """The owner's decision of 2026-12-01: at δ = 350 keV and a TeV, χ₂ is within 10⁻⁶ m of χ₁ and cannot decay to it
    (below 2mₑ), a second stable component whose relic ADROIT does not compute. That leaves Ωh² undecided, named,
    and no longer refuses the signal fit: the prediction is computed (a TeV χ at 350 keV is beyond germanium's
    reach: zero events, not a refusal)."""
    [(_, spec)] = promote.models_for(None, _candidate(mass=mass))
    engine, point, _ = classify(spec)
    assert "several stable components" in engine.domain(point) and engine.signal_domain(point) == ""
    trial = predict(engine, point, registry.load_module("CDMS II Ge (2009)"), 0.5)
    assert trial.signal_events >= 0.0


@pytest.mark.slow
@pytest.mark.parametrize("mass, delta", [(100.0, 20.0), (1000.0, 300.0)])
def test_an_isoscalar_inelastic_candidate_is_promoted_to_a_complete_study(tmp_path, mass, delta) -> None:
    """End to end (OB-12): a Signal-best-fits run's isoscalar inelastic O1 candidate, promoted without a budget, makes
    one Explain a signal study of the pseudo-Dirac completion, which completes: its band is fitted with the candidate's
    splitting, and where the partner is too close to decay its relic is undecided with the reason named."""
    from adroit.orchestrator import single_idea
    label = f"O1s@{mass:g},d={delta:g}"
    request = signal.SignalRequest(experiment="CDMS II Ge (2009)", null_modules=[], toys=200, leaders=1, candidates=[
        signal.Candidate(label=label, card_id="O1", isospin="s", mass_gev=mass, splitting_kev=delta)])
    parent = tmp_path / "runs" / "signal_run"
    parent.mkdir(parents=True)
    (parent / "result.json").write_text(signal.run(request).model_dump_json())
    out = promote.promote(parent, [label], {"toys": 200, "grid": 4, "masses": 2})
    assert len(out.children) == 1 and not out.undetermined, out.undetermined
    [child] = out.children
    assert child.origin == promote.INELASTIC_ORIGIN
    study = single_idea.SingleIdeaResult.model_validate_json((Path(child.folder) / "result.json").read_text())
    assert study.band and all(b.physical_fit is not None for b in study.band)          # fitted, not refused
    print(mass, delta, study.level, "|", study.summary[:160], "|", study.thermal_pending)
    if any(b.point is not None for b in study.band) and delta / (mass * 1e6) < 1e-6:
        assert not study.thermal                     # χ₂ too close to decay: the relic undecided, and why named
        assert "several stable components" in " ".join(study.thermal_pending)
