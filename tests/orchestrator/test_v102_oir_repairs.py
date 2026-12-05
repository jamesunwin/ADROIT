"""The auditor's recheck of OB-12 and the OI repairs (``audit/v102_oi_ob12_audit.md``, 2026-12-01): OIR-01 to OIR-09."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from adroit.core.model_spec import ModelSpec
from adroit.model_building import dd_matching as dd
from adroit.orchestrator import promote, signal
from adroit.parameter_space import library, simplified, standard_binding
from adroit.parameter_space.classify import Unsupported, classify
from adroit.parameter_space.portals import generic_dd
from adroit.parameter_space.portals.generic import GenericModel


def _completion(m_chi=100.0, delta=350.0):
    engine, point, _ = classify(simplified.inelastic_model(m_chi, delta))
    return engine, point


# --- OIR-01 (severe): the completion is vectorial for every quark generation ----------------------------------------

def test_the_completion_couples_vectorially_and_equally_to_all_six_quarks() -> None:
    """uR and dR had defaulted to one generation: s, c, b and t had lost their right-handed coupling (an axial current,
    and Ωh² 0.12 for 0.087 at one point). Every quark now has the same vector coupling and no axial one."""
    engine, point = _completion()
    mb, rules, _ = engine.at(point)
    dm = mb.spectrum.dark_matter().name
    partner = next(s.name for s in mb.spectrum.states if s.parity == -1 and s.name != dm)
    [exchange] = dd.exchanges(rules, dm, partner, "D")
    assert set(exchange.quarks) == {"u", "d", "s", "c", "b", "t"}
    vector = exchange.quarks["u"][0]
    for q, (v, a) in exchange.quarks.items():
        assert v == pytest.approx(vector, rel=1e-12) and abs(a) < 1e-12 * abs(vector), q


# --- OIR-02 (severe) and OIR-05 (high): the inelastic matching -------------------------------------------------------

def _stub_matching(monkeypatch, dm_part, quarks, spin=0):
    exchange = dd.Exchange("X", 100.0, spin, dm_part, quarks)
    monkeypatch.setattr(dd, "exchanges", lambda rules, a, b, kind: [exchange])
    monkeypatch.setattr(dd, "_carried", lambda mb, x, masses, notes: masses)
    mb = SimpleNamespace(spectrum=SimpleNamespace(dark_matter=lambda: SimpleNamespace(name="chi1", mass_gev=100.0)))
    return generic_dd.inelastic_couplings(mb, None, "chi2")


def test_a_top_only_scalar_transition_keeps_its_gluon_coupling(monkeypatch) -> None:
    """OIR-02: the top was not integrated out, so a scalar exchange's top-induced gluon coupling was lost (a top-only
    exchange became no coupling at all). It is integrated out as the ordinary matching does."""
    nucleon, why = _stub_matching(monkeypatch, (1.0 + 0j, 0j), {"t": (1.0 + 0j, 0j)})
    assert why == "" and nucleon is not None and nucleon.c1_p != 0 and nucleon.c1_p == pytest.approx(nucleon.c1_n)


@pytest.mark.parametrize("dm_part, quark, operator", [((0j, 1.0 + 0j), (1.0 + 0j, 0j), "C62"),
                                                      ((1.0 + 0j, 0j), (0j, 1.0 + 0j), "C63")],
                         ids=["axial_dark_current_vector_quarks", "vector_dark_current_axial_quarks"])
def test_a_momentum_suppressed_transition_is_refused_by_name(monkeypatch, dm_part, quark, operator) -> None:
    """OIR-05: an off-diagonal operator that is not O1 or O4 at q → 0 had been dropped, the splitting set to 0 and the
    interaction left a zero O1. It is refused, naming the operator."""
    nucleon, why = _stub_matching(monkeypatch, dm_part, {"u": quark, "d": quark}, spin=1)
    assert nucleon is None and operator in why and "not computed" in why


def test_an_unreduced_inelastic_model_refuses_its_signal_fit(monkeypatch) -> None:
    """OIR-05: where the inelastic couplings are not established, the fit refuses with the reason, never a zero
    prediction."""
    engine, point = _completion()
    found = engine.scattering(point)
    monkeypatch.setattr(GenericModel, "scattering", lambda self, p: generic_dd.Scattering(
        found.nucleon, found.matching, "inelastic", inelastic=True, splitting_kev=350.0, inelastic_nucleon=None,
        inelastic_reason="its off-diagonal vertex gives momentum-suppressed operators (C62)"))
    assert "inelastic scattering is not computed: its off-diagonal vertex gives momentum-suppressed operators (C62)" \
        in engine.signal_domain(point)


# --- OIR-03 (high): the fit keeps the dark matter's stability check -------------------------------------------------

def test_a_coloured_lighter_partner_refuses_the_signal_fit() -> None:
    """A Majorana singlet at 300 GeV with a coloured odd partner at 250 GeV: the lightest odd state is coloured, the
    stable relic, not the dark matter. The fit had been computed (q0 = 3.5); it is refused before any prediction."""
    fields = [{"name": "chi", "role": "dark_matter", "spin": 0.5, "self_conjugate": True, "dark_parity": -1,
               "mass_gev": 300.0},
              {"name": "Phi", "role": "mediator", "spin": 0, "dark_parity": -1, "mass_gev": 250.0,
               "charges": {"su3": "3", "hypercharge": 2 / 3}},
              {"name": "uR", "role": "standard_model", "spin": 0.5, "chirality": "R",
               "charges": {"su3": "3", "hypercharge": 2 / 3}}]
    terms = [{"fields": [{"field": "Phi", "conjugate": True}, {"field": "chi", "conjugate": True}, {"field": "uR"}],
              "lorentz": "chiral", "coupling": "y", "plus_hc": True}]
    spec = ModelSpec.model_validate({"name": "coloured", "phase": "unbroken", "fields": fields, "terms": terms,
                                     "couplings": [{"name": "y", "value": 0.8}]})
    engine = GenericModel.of(spec, sommerfeld=False)
    point = engine.point()
    assert engine.domain(point) and engine.signal_domain(point) == engine.domain(point)


# --- OIR-04 (high): no unused coupling escapes the renamed-model guard ----------------------------------------------

@pytest.mark.parametrize("extra", [0, 1, 3, 4])
def test_a_renamed_inelastic_dark_photon_with_unused_couplings_is_refused(extra) -> None:
    """g_D renamed and unused couplings added (4, 6 and 7 couplings had reached the elastic dark photon)."""
    spec = standard_binding._renamed(library.entry("inelastic_dark_photon").benchmark_spec(), {"g_D": "g_dark"})
    spec = spec.model_copy(update={"couplings": [*spec.couplings, *[
        spec.couplings[0].model_copy(update={"name": f"unused{i}", "value": 0.3}) for i in range(extra)]]})
    with pytest.raises(Unsupported, match="with its couplings renamed"):
        classify(spec)
    assert type(classify(library.entry("dark_photon_dirac").benchmark_spec())[0]).__name__ == "DarkPhoton"


# --- OIR-06 (high): the solar reference stays the published elastic one -------------------------------------------

def test_the_solar_reference_capture_is_elastic_and_the_model_s_inelastic(monkeypatch) -> None:
    from adroit.constraints import capture, mixtures
    from adroit.core.dm_state import InteractionModel, OperatorCoefficient
    from adroit.parameter_space import scan, searches
    from adroit.parameter_space.classes import Point
    seen = []
    cls = SimpleNamespace(sigma_v_today=lambda p, v: {"b b~": 1e-26}, self_conjugate=lambda: True,
                          mass_splitting_kev=lambda p: 20.0,
                          interaction=lambda p: InteractionModel(name="m", layer="nonrelativistic", coefficients=[OperatorCoefficient(
                              operator=4, proton=1e-6, neutron=1e-6)]))
    monkeypatch.setattr(searches, "dm_mass", lambda c, p: p.m_chi)
    monkeypatch.setattr(searches, "today_unknown", lambda c, p: "")
    monkeypatch.setattr(capture, "available", lambda: True)
    monkeypatch.setattr(capture, "capture_rate", lambda particle, interaction, **k: seen.append(
        particle.mass_splitting_kev) or 1.0)
    monkeypatch.setattr(capture, "equilibrium_fraction", lambda *a, **k: 1.0)
    curve = next(iter(scan._icecube_limits()))
    monkeypatch.setattr(mixtures, "bound", lambda name, sun, m, per_rate: (per_rate(curve), SimpleNamespace(
        excluded=None, ratio=None, why=lambda: ""))[1])
    scan._icecube(cls, Point(m_chi=500.0, m_med=1000.0, g_chi=1.0))
    assert seen[0] == pytest.approx(20.0) and seen[1:] and all(s == 0.0 for s in seen[1:])


# --- OIR-07 (high): promotion checks the interaction that was fitted -----------------------------------------------

def _candidate(interaction=None, **extra):
    return signal.Candidate(label="O1s@1000,d=350", card_id="O1", isospin="s", mass_gev=1000.0, splitting_kev=350.0,
                            interaction=interaction, **extra)


@pytest.mark.parametrize("operator, neutron, q_power", [(4, 1e-6, 0), (1, -1e-6, 0), (1, 1e-6, 2)],
                         ids=["O4", "isovector", "momentum_dependent"])
def test_an_explicit_interaction_that_is_not_an_isoscalar_o1_is_not_promoted(operator, neutron, q_power) -> None:
    from adroit.core.dm_state import InteractionModel, OperatorCoefficient
    fitted = InteractionModel(name="x", layer="nonrelativistic", coefficients=[OperatorCoefficient(operator=operator, proton=1e-6,
                                                                          neutron=neutron, q_power=q_power)])
    candidate = _candidate(fitted)
    assert promote.models_for(None, candidate) == []
    assert "its fitted interaction is not an isoscalar O1" in promote.completion_refusal(candidate)


def test_an_explicit_isoscalar_o1_and_the_ordinary_card_are_still_promoted() -> None:
    from adroit.core.dm_state import InteractionModel, OperatorCoefficient
    o1 = InteractionModel(name="x", layer="nonrelativistic", coefficients=[OperatorCoefficient(operator=1, proton=1e-6, neutron=1e-6)])
    for candidate in (_candidate(), _candidate(o1)):
        assert [o for o, _ in promote.models_for(None, candidate)] == [promote.INELASTIC_ORIGIN]


# --- OIR-08 (medium): the relic is undecided wherever the partner cannot decay --------------------------------------

@pytest.mark.parametrize("m_chi, delta", [(5.0, 350.0), (100.0, 20.0), (100.0, 350.0), (1000.0, 350.0)])
def test_the_completion_s_relic_is_undecided_on_physics_not_a_mass_tolerance(m_chi, delta) -> None:
    """At 100 GeV, 350 keV had been computed (Ωh² = 0.194) and 20 keV left undecided: a relative tolerance had decided.
    No channel is open below 2mₑ or the lightest hadron, so it is undecided throughout, and the fit is computed."""
    engine, point = _completion(m_chi, delta)
    assert "several stable components" in engine.domain(point) and engine.signal_domain(point) == ""


# --- OIR-09 (medium): the fitted coupling is never tied as well ---------------------------------------------------

def test_the_fitted_coupling_cannot_also_be_the_tied_coordinate() -> None:
    spec = simplified.inelastic_model(100.0, 350.0)
    with pytest.raises(ValueError, match="is the coupling this model's fit varies"):
        GenericModel.for_spec(spec, tie="g_chi")
    from adroit.parameter_space.scan_setup import active_coordinates
    assert active_coordinates(GenericModel.for_spec(spec, tie="Zp")).count("g_chi") == 1


# --- the auditor's OS-02 (high): the partner's decay, by both final masses, through cascades, never overridden ------------

def _rules(particles, vertices):
    def particle(name, mass, parity, spin=0.5, colour="1", charge=0.0):
        return SimpleNamespace(name=name, mass=mass, parity=parity, spin=spin, colour=colour, charge=charge)
    return SimpleNamespace(particles=[particle(*p) for p in particles],
                           vertices=[SimpleNamespace(kind=k, legs=legs) for k, legs in vertices])


def _components(rules, dm="chi1"):
    from adroit.parameter_space.portals import generic
    mass = next(p.mass for p in rules.particles if p.name == dm)
    mb = SimpleNamespace(spectrum=SimpleNamespace(dark_matter=lambda: SimpleNamespace(name=dm, mass_gev=mass)))
    return generic._components(mb, rules)


def test_a_decay_to_two_unequal_fermions_needs_both_their_masses() -> None:
    """100 and 100.02 GeV, a 500 GeV vector coupling e and μ: 0.02 GeV is below m_e + m_μ (0.106 GeV); twice m_e had
    been used, so the decay was called open."""
    from adroit.parameter_space.portals import generic
    def rules(heavy):
        return _rules([("chi1", 100.0, -1), ("chi2", heavy, -1), ("V", 500.0, 1, 1), ("e", 0.000511, 1),
                       ("mu", 0.105658, 1)],
                      [("FFV", ["chi2", "chi1", "V"]), ("FFV", ["e", "mu~", "V"])])
    assert generic._decays(rules(100.02), "chi1", "chi2", 0.02) == generic.CLOSED
    assert "has no open decay to it" in _components(rules(100.02))
    assert generic._decays(rules(100.2), "chi1", "chi2", 0.2) == generic.OPEN and _components(rules(100.2)) == ""


def test_a_partner_decaying_through_a_lighter_one_is_not_stable() -> None:
    """d = 100, p2 = 110, p3 = 120 GeV and a 1 GeV scalar: p3 → p2 a → d a a. Only a direct decay had been sought."""
    from adroit.parameter_space.portals import generic
    rules = _rules([("d", 100.0, -1), ("p2", 110.0, -1), ("p3", 120.0, -1), ("a", 1.0, 1, 0)],
                   [("FFS", ["p3", "p2", "a"]), ("FFS", ["p2", "d", "a"])])
    assert generic._decays(rules, "d", "p3", 20.0) == generic.CLOSED
    assert generic._reaches(rules, SimpleNamespace(name="d"))["p3"] == (generic.OPEN, "")
    assert _components(rules, "d") == ""


def test_an_open_decay_is_not_overridden_by_the_degeneracy_tolerance() -> None:
    """1 TeV and 350 keV (3.5 × 10⁻⁷ relative) with a massless-neutrino current: the decay is open, and the relative
    tolerance (10⁻⁶) had refused it first. Without the neutrinos it is closed, and named degenerate."""
    with_neutrinos = _rules([("chi1", 1000.0, -1), ("chi2", 1000.00035, -1), ("Zp", 1000.0, 1, 1), ("nu", 0.0, 1),
                             ("u", 0.0022, 1, 0.5, "3")],
                            [("FFV", ["chi2", "chi1", "Zp"]), ("FFV", ["nu", "nu~", "Zp"]), ("FFV", ["u", "u~", "Zp"])])
    assert _components(with_neutrinos) == ""
    without = _rules([("chi1", 1000.0, -1), ("chi2", 1000.00035, -1), ("Zp", 1000.0, 1, 1), ("u", 0.0022, 1, 0.5, "3")],
                     [("FFV", ["chi2", "chi1", "Zp"]), ("FFV", ["u", "u~", "Zp"])])
    assert "is degenerate with the dark matter" in _components(without)


@pytest.mark.parametrize("gap, expected", [(0.13, "closed"), (0.2, "unresolved"), (0.42, "unresolved"),
                                           (2.1, "open")])
def test_a_quark_pair_is_closed_below_the_lightest_hadron_and_unresolved_until_open(gap, expected) -> None:
    """The auditor's OS-02: the π⁰ threshold does not establish an isoscalar vector's hadronic decay (it has no one-pion
    channel); between the lightest hadron and 2 GeV above the quarks the channel depends on the current, not computed:
    the relic is left undecided, named so."""
    from adroit.parameter_space.portals import generic
    rules = _rules([("chi1", 100.0, -1), ("chi2", 100.0 + gap, -1), ("Zp", 1000.0, 1, 1),
                    ("u", 0.0022, 1, 0.5, "3"), ("d", 0.0047, 1, 0.5, "3")],
                   [("FFV", ["chi2", "chi1", "Zp"]), ("FFV", ["u", "u~", "Zp"]), ("FFV", ["d", "d~", "Zp"])])
    assert generic._decays(rules, "chi1", "chi2", gap) == expected
    found = _components(rules)
    assert (found == "") if expected == "open" else ("several stable components" in found)
    if expected == "unresolved":
        assert "depends on the current" in found


# --- the auditor's OS-06 (medium): the guard asserts no model the declarations do not establish ---------------------------

def _with_unused(spec, dimension, name="spare"):
    extra = spec.couplings[0].model_copy(update={"name": name, "value": 0.1, "mass_dimension": dimension})
    return spec.model_copy(update={"couplings": [*spec.couplings, extra]})


@pytest.mark.parametrize("dimension", [1, 2])
def test_the_elastic_dark_photon_with_an_unused_coupling_is_the_elastic_dark_photon(dimension) -> None:
    spec = _with_unused(library.entry("dark_photon_dirac").benchmark_spec(), dimension)
    assert type(classify(spec)[0]).__name__ == "DarkPhoton"


def test_an_unused_coupling_of_the_splitting_s_dimension_is_not_asserted_the_splitting() -> None:
    """The auditor's case: the elastic dark photon with one unused dimension-zero coupling had been refused as the inelastic
    dark photon renamed. Which it is, the model does not establish: the refusal says so, and how to settle it."""
    spec = _with_unused(library.entry("dark_photon_dirac").benchmark_spec(), 0)
    with pytest.raises(Unsupported, match="which model this is is not established") as refused:
        classify(spec)
    assert "remove the coupling no term uses" in str(refused.value)


def test_a_coupling_shared_by_two_terms_is_not_two_couplings_renamed() -> None:
    """Every name had been erased to one token, so one coupling standing in two terms matched two couplings. It is no
    renaming, and not shown to be another model either: refused as tied (the auditor's OT2-02), never computed elastic."""
    entry = library.entry("inelastic_dark_photon").benchmark_spec()
    mine = standard_binding._used(entry)
    if len(mine) < 2 or len({c.mass_dimension for c in mine[:2]}) != 1:
        pytest.skip("the entry has no two couplings of one dimension in its terms")
    shared = standard_binding._renamed(entry, {mine[1].name: mine[0].name})
    shared = shared.model_copy(update={"couplings": [c for c in shared.couplings if c.name != mine[0].name or
                                                     c is next(x for x in shared.couplings if x.name == mine[0].name)]})
    assert standard_binding.correspondence(shared, entry) == standard_binding.TIED


# --- the auditor's OT2-02 (high): a shared coupling does not send the inelastic dark photon to the elastic one -------------

def test_a_coupling_shared_between_the_inelastic_dark_photon_s_terms_is_refused_not_computed_elastic() -> None:
    """The auditor's case: g_D's term given eps instead, every declaration and value kept (Δ = 0.1 still declared). The
    general map had computed the elastic dark photon, its splitting 0 for 10⁷ keV, and a nonzero CDMS II rate where
    the model has none."""
    import re
    entry = library.entry("inelastic_dark_photon").benchmark_spec()
    terms = [t.model_copy(update={"coupling": re.sub(r"\bg_D\b", "eps", t.coupling)}) for t in entry.terms]
    shared = entry.model_copy(update={"terms": terms})
    assert standard_binding.correspondence(shared, entry) == standard_binding.TIED
    with pytest.raises(Unsupported, match="which model this is is not established") as refused:
        classify(shared)
    assert "a coupling shared between terms" in str(refused.value)
    assert type(classify(entry)[0]).__name__ == "InelasticDarkPhoton"


# --- the auditor's OT2-03 (high): a state assumed to decay is no proof of another's decay ---------------------------------

def _charged_cascade(gap_mev):
    """d (neutral dark matter, 100 GeV), c (charged, gap_mev above it), n (neutral, 110 GeV); c → d W* → d e ν, and
    n → c a through a 1 GeV charged scalar a."""
    return _rules([("d", 100.0, -1), ("c", 100.0 + gap_mev / 1000, -1, 0.5, "1", 1.0), ("n", 110.0, -1),
                   ("W", 80.4, 1, 1, "1", 1.0), ("a", 1.0, 1, 0, "1", 1.0), ("e", 0.000511, 1, 0.5, "1", -1.0),
                   ("nu", 0.0, 1)],
                  [("FFV", ["c", "d", "W"]), ("FFV", ["e", "nu~", "W"]), ("FFS", ["n", "c", "a"])])


def test_a_neutral_cascade_through_a_charged_state_not_shown_to_decay_is_unresolved() -> None:
    """The auditor's case: c's 10 keV gap is below the electron's mass, so c → d is closed; n → c is open. n had been
    accepted as decaying to the dark matter through c, whose own decay was only assumed."""
    from adroit.parameter_space.portals import generic
    rules = _charged_cascade(0.01)
    reached = generic._reaches(rules, SimpleNamespace(name="d"))
    assert reached["c"] == (generic.ASSUMED, "") and reached["n"] == (generic.UNRESOLVED, "c")
    assert "decays to it only through c, a charged or coloured state" in _components(rules, "d")


def test_a_neutral_cascade_through_a_charged_state_that_decays_is_open() -> None:
    from adroit.parameter_space.portals import generic
    rules = _charged_cascade(5.0)                                    # 5 MeV: c → d e ν is open
    assert generic._reaches(rules, SimpleNamespace(name="d"))["n"] == (generic.OPEN, "")
    assert _components(rules, "d") == ""


def test_a_neutral_state_with_its_own_route_is_open_whatever_the_charged_one() -> None:
    from adroit.parameter_space.portals import generic
    rules = _charged_cascade(0.01)
    rules.particles.append(SimpleNamespace(name="s", mass=1.0, parity=1, spin=0, colour="1", charge=0.0))
    rules.vertices.append(SimpleNamespace(kind="FFS", legs=["n", "d", "s"]))
    assert generic._reaches(rules, SimpleNamespace(name="d"))["n"] == (generic.OPEN, "")
    assert _components(rules, "d") == ""
