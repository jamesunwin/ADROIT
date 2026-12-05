"""OT-01 (1.0.2): a model on the generic route gets a plane. (a) m_med can be tied to a mediator's mass, a vector massive
through a vacuum value (the vacuum values scaled as the builder does), or a positive coupling; the Higgsed B − L gets
(m_Z′, m_χ) by default. (b) The model builder may propose the plane (paid, opt-in): its proposal is checked
deterministically and opens Track 1's form filled in. Offline: fake model builders, no scan."""
from __future__ import annotations

import pytest
import yaml

from adroit.agents.ideas import ModelProposal, ModelProposals, ValueProposals
from adroit.agents.llm import FakeLLMClient
from adroit.agents.plane import AxisChoice, PlaneProposal
from adroit.core.model_spec import FieldRole, ModelField
from adroit.orchestrator import ideas, plane_choice
from adroit.parameter_space.classify import classify
from adroit.parameter_space.portals.generic import GenericModel, tie_candidates
from adroit.parameter_space.scan_setup import default_axes
from tests.model_building.test_usable_models_open_items import B_MINUS_L, bl, values


def higgsed_b_minus_l():
    """The builder's B − L with its Z′ massive through a charge-2 dark Higgs (g = 0.2, v = 3 TeV: m_Z′ = 1.2 TeV)."""
    sm = [ModelField(name="Q", role=FieldRole.standard_model, spin=0.5, chirality="L", generations=3,
                     charges=bl(1 / 3, su3="3", su2=2, hypercharge=1 / 6)),
          ModelField(name="uR", role=FieldRole.standard_model, spin=0.5, chirality="R", generations=3,
                     charges=bl(1 / 3, su3="3", hypercharge=2 / 3)),
          ModelField(name="dR", role=FieldRole.standard_model, spin=0.5, chirality="R", generations=3,
                     charges=bl(1 / 3, su3="3", hypercharge=-1 / 3)),
          ModelField(name="L", role=FieldRole.standard_model, spin=0.5, chirality="L", generations=3,
                     charges=bl(-1.0, su2=2, hypercharge=-0.5)),
          ModelField(name="eR", role=FieldRole.standard_model, spin=0.5, chirality="R", generations=3,
                     charges=bl(-1.0, hypercharge=-1.0))]
    fields = [ModelField(name="chi", role=FieldRole.dark_matter, spin=0.5, dark_parity=-1, mass_gev=500.0,
                         charges=bl(1.0)),
              ModelField(name=B_MINUS_L, role=FieldRole.mediator, spin=1, self_conjugate=True, dark_parity=1),
              ModelField(name="S", role=FieldRole.mediator, spin=0, self_conjugate=False, dark_parity=1,
                         mass_gev=1500.0, vev_gev=3000.0, charges=bl(2.0)),
              ModelField(name="nuR", role=FieldRole.mediator, spin=0.5, chirality="R", generations=3, dark_parity=1,
                         mass_gev=1000.0, charges=bl(-1.0)), *sm]
    fake = FakeLLMClient([ModelProposals(proposals=[ModelProposal(name="B-L Higgsed", fields=fields)]),
                          ValueProposals(models=[values(("g_BmL", 0.2))]), ValueProposals()])
    return ideas.run(ideas.IdeaRequest(text="a Higgsed B-L Z' with Dirac dark matter"), fake).models[0].general


@pytest.fixture(scope="module")
def spec():
    return higgsed_b_minus_l()


def test_the_higgsed_b_minus_l_gets_the_z_prime_mass_plane_by_default(spec) -> None:
    cls, point, _ = classify(spec)
    assert isinstance(cls, GenericModel) and cls.tied == B_MINUS_L and point.m_med == pytest.approx(1200.0)
    x, y = default_axes(cls, point, n=4)
    assert (x.parameter, y.parameter) == ("m_med", "m_chi") and cls.labels["m_med"] == f"m_{B_MINUS_L} (GeV) (m_med)"
    for m in (600.0, 2400.0):                                  # the vacuum value scaled for it, as the builder does
        mb, _, _ = cls.at(point.model_copy(update={"m_med": m}))
        assert mb.spectrum.state(B_MINUS_L).mass_gev == pytest.approx(m, rel=1e-6)


def test_the_coordinates_and_a_refused_one(spec) -> None:
    names = [name for name, _ in tie_candidates(spec)]
    assert names == [B_MINUS_L, "nuR", "g_BmL"]               # lam_S (negative) cannot be a positive axis
    with pytest.raises(ValueError, match="cannot be the second coordinate"):
        GenericModel.for_spec(spec, tie="Q")
    coupling = GenericModel.for_spec(spec, tie="g_BmL")
    x, _ = default_axes(coupling, coupling.point(), n=4)
    assert coupling.labels["m_med"] == "g_BmL (m_med)" and (x.low, x.high) == pytest.approx((0.02, 2.0))


def test_the_tie_reaches_the_review_the_command_and_the_request(spec, tmp_path) -> None:
    from adroit.orchestrator.track1 import Track1Request
    from adroit.ui import forms
    text = yaml.safe_dump(spec.model_dump(mode="json"))
    _, default_setup, default_token = forms.review_scan(text)
    _, setup, token = forms.review_scan(text, tie="g_BmL")
    assert token != default_token and setup.labels["m_med"] == "g_BmL (m_med)"
    assert forms.track1_command(tmp_path / "m.yaml", tmp_path, tie="g_BmL")[-2:] == ["--tie", "g_BmL"]
    assert "tie" not in Track1Request(spec=spec).model_dump() and Track1Request(spec=spec, tie="g_BmL").tie == "g_BmL"


@pytest.fixture
def approved(spec):
    """The model approved into the library, and an intake session with a $1 cap for the proposal."""
    from adroit.orchestrator.model_approval import model_identity
    from adroit.orchestrator.model_intake import Intake
    service = Intake()
    session = service.start(1.0, "claude-opus-5-5")
    draft = service.step(session.session_id, "typed", text=yaml.safe_dump(spec.model_dump(mode="json")))
    choice = draft.choices[0]
    revision = service.approve(session.session_id, draft.step_id, 0, confirmed=True,
                               expected_model_hash=model_identity(choice.spec), tex=choice.tex)
    return service, session.session_id, revision.reference


def _proposal(tie=B_MINUS_L, x=("m_med", 100.0, 5000.0), y=("m_chi", 10.0, 3000.0)) -> PlaneProposal:
    return PlaneProposal(tie=tie, x=AxisChoice(coordinate=x[0], low=x[1], high=x[2]),
                         y=AxisChoice(coordinate=y[0], low=y[1], high=y[2]),
                         reason="the resonance band m_chi ≈ m_Z′/2 and the dilepton limits at low m_Z′")


def test_the_model_builder_s_plane_is_checked_saved_and_opens_the_form(approved) -> None:
    service, session, reference = approved
    fake = FakeLLMClient([_proposal()])
    choice = plane_choice.propose(service, session, reference, llm=fake)
    assert choice.tie == B_MINUS_L and choice.x.startswith("m_med:100:5000:log") and choice.y.startswith("m_chi:10:")
    assert (service.folder(session) / f"plane_{choice.choice_id}.json").is_file()
    link = plane_choice.form_link(choice)
    assert link.startswith("/new/track1?") and f"tie={B_MINUS_L}" in link and "catalog=" in link
    sent = fake.calls[0]["messages"][0]["content"]
    assert B_MINUS_L in sent and "g_BmL" in sent and "coordinates_m_med_can_be" in sent


@pytest.mark.parametrize("bad, why", [(_proposal(tie="Q"), "cannot be the second coordinate"),
                                      (_proposal(x=("m_chi", 10.0, 100.0)), "must be different"),
                                      (_proposal(x=("m_med", 5000.0, 100.0)), "low < high")])
def test_a_proposal_outside_the_model_s_coordinates_is_refused_never_mended(approved, bad, why) -> None:
    service, session, reference = approved
    with pytest.raises(ValueError, match=why):
        plane_choice.propose(service, session, reference, llm=FakeLLMClient([bad]))


def test_a_library_engine_s_model_keeps_its_own_plane(tmp_path) -> None:
    from tests.ui.test_model_library import stored
    r = stored()                                              # a model a library engine computes
    from adroit.orchestrator.model_intake import Intake
    service = Intake()
    session = service.start(1.0, "claude-opus-5-5").session_id
    with pytest.raises(ValueError, match="library engine, whose own plane applies"):
        plane_choice.propose(service, session, r.reference, llm=FakeLLMClient([_proposal()]))


@pytest.mark.parametrize("tie", ["g_BmL", "nuR1", ""])         # nuR1: one generation, as the coordinates list it
def test_a_chosen_coordinate_is_rebuilt_for_replay_and_resume(spec, tie) -> None:
    """The auditor's B34-05 (high): the rebuild for replay and resume classified the typed model without its chosen tie, so
    a run with one was refused as a differing class. Rebuilt with it, a coupling tie, a mass tie and the default (an old
    request, no tie) each match their stored class; a class edited after saving is still refused."""
    from adroit.orchestrator.track1 import MISMATCH, Track1Request, checked_class, rebuilt_class
    request = Track1Request(spec=spec, tie=tie)
    stored, _, _ = classify(spec, tie=tie)
    assert rebuilt_class(request) == stored and checked_class(request, stored) == stored
    assert stored.tied == (tie or B_MINUS_L)
    edited = stored.model_copy(update={"tied": "g_BmL" if tie != "g_BmL" else B_MINUS_L})
    with pytest.raises(ValueError, match=MISMATCH[:30]):
        checked_class(request, edited)
