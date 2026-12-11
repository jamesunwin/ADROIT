"""OR-05 in the workbench's paid forms (the owner, 2026-12-10): with OpenAI's requests on the person's own plan, a
form's model opens on the model the plan serves, and where every model a run asks is on the plan its dollar budget
is replaced by an approval of the plan's use; with an Anthropic model chosen the budget is back. A run approved so is
given no API key. The tools are stood in for; nothing is launched (``capture``)."""
from __future__ import annotations

from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from nicegui.testing import User

from adroit.agents import subscription
from adroit.ui import forms
from adroit.ui.app import build_pages
from tests.agents.test_v103_subscription import Tools, fresh_choice
from tests.ui.test_auto_approve import _select, _tick, capture
from tests.ui.test_model_library import stored

PLAN_BOX = "I approve this subscription usage (your ChatGPT plan, through Codex)"
SPEND_BOX = "I approve this spend"
MODEL = "language model (paid)"


@pytest.fixture
def model_page(user: User, tmp_path, monkeypatch):
    """A saved model's page, whose "Find relevant limits" form has a model, a figures box and a budget gate;
    ``open(plan)`` opens it with OpenAI's requests on the plan or on an API key, and gives what was launched."""
    async def open_(plan: bool) -> list[dict]:
        from adroit.ui import accounts
        calls = capture(monkeypatch)
        fresh_choice(monkeypatch)
        Tools(monkeypatch)
        if plan:
            accounts.choose("openai", "codex")
        revision = stored()
        build_pages(tmp_path / "runs")
        await user.open("/models/view?" + urlencode({"reference": revision.reference}))
        return calls
    return open_


async def test_on_an_api_key_the_forms_are_as_they_were(user: User, model_page) -> None:
    calls = await model_page(plan=False)
    assert _select(user, MODEL).value == "claude-opus-5-5"
    await user.should_see(SPEND_BOX)
    await user.should_not_see(PLAN_BOX)
    _select(user, MODEL).value = "gpt-6.2-astra"            # OpenAI's model on a key: a dollar budget, as before
    await user.should_see(SPEND_BOX)
    await user.should_not_see(PLAN_BOX)
    _tick(user).value = True
    user.find(marker="discover").click()
    await user.should_see("Run:")
    assert calls[0]["approval"] == "click" and calls[0]["confirmed_budget"] == 1.0


async def test_on_a_plan_the_model_is_the_plan_s_and_its_use_is_approved_in_place_of_a_budget(user: User,
                                                                                               model_page) -> None:
    calls = await model_page(plan=True)
    assert _select(user, MODEL).value == "gpt-6.2-astra"    # the plan's default, not the first model it serves
    assert _select(user, MODEL).system_default == "claude-opus-5-5"      # what auto-approve reads is unchanged
    await user.should_see(PLAN_BOX)
    await user.should_see("nothing is billed to an API key")
    await user.should_not_see(SPEND_BOX)
    assert _tick(user, PLAN_BOX).value is False             # never ticked for the person
    user.find(marker="discover").click()
    await user.should_see("tick the box to approve this use of your ChatGPT plan")
    assert calls == []
    _tick(user, PLAN_BOX).value = True
    user.find(marker="discover").click()
    await user.should_see("Run:")
    [call] = calls
    assert call["approval"] == "plan" and call["confirmed_budget"] == forms.CAP_USD
    command = call["command"]
    assert command[command.index("--budget") + 1] == f"{forms.CAP_USD:g}" and "gpt-6.2-astra" in command


async def test_another_model_or_a_request_that_needs_a_key_brings_the_budget_back(user: User, model_page) -> None:
    """The owner, 2026-12-10: "if the drop down is changed to an Anthropic model then the existing budget cap
    should still appear". The plan's approval does not carry to it, nor back."""
    calls = await model_page(plan=True)
    _tick(user, PLAN_BOX).value = True
    _select(user, MODEL).value = "gpt-5.6-sol"              # OpenAI's other model: on the plan too, the tick kept
    await user.should_see(PLAN_BOX)
    await user.should_not_see(SPEND_BOX)
    assert _tick(user, PLAN_BOX).value is True
    _select(user, MODEL).value = "claude-opus-5-5"          # Anthropic's: a dollar budget
    await user.should_see(SPEND_BOX)
    await user.should_not_see(PLAN_BOX)
    user.find(marker="discover").click()
    await user.should_see("tick the box to approve spending up to $1.00")
    assert calls == []
    _select(user, MODEL).value = "gpt-6.2-astra"
    await user.should_see(PLAN_BOX)
    await user.should_not_see(SPEND_BOX)
    assert _tick(user, PLAN_BOX).value is False             # the earlier tick was not kept
    user.find(marker="figures").elements.pop().value = True # pages sent as images: an API key's request
    await user.should_see(SPEND_BOX)
    await user.should_not_see(PLAN_BOX)


def test_what_is_on_a_plan(monkeypatch) -> None:
    from adroit.ui import accounts
    fresh_choice(monkeypatch)
    assert not any(subscription.on_plan(m) for m in ("gpt-6.2-astra", "gpt-5.6-sol", "claude-opus-5-5"))
    accounts.choose("openai", "codex")
    assert subscription.on_plan("gpt-6.2-astra") and subscription.on_plan("gpt-5.6-sol")
    assert not subscription.on_plan("claude-opus-5-5")
    monkeypatch.setattr(subscription, "NOT_ON_PLAN", {"codex": {"gpt-5.6-sol": "a test's entry"}})
    assert not subscription.on_plan("gpt-5.6-sol")          # a model the plan does not serve is a key's
    assert forms.check_plan(False).ok is False
    approved = forms.check_plan(True, "your ChatGPT plan")
    assert approved.ok and approved.approval == "plan" and approved.amount == forms.CAP_USD


def test_a_run_approved_for_a_plan_only_is_given_no_api_key(monkeypatch) -> None:
    """No dollar amount was approved, so no step of the run can spend on a key, when it is started or resumed: its
    environment holds an empty key for each provider (which wins over ``.env``) and the plan as its account."""
    from adroit.ui import runner
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-in-the-workbench")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-in-the-workbench")
    given = runner._plan_only(SimpleNamespace(approval="plan"))
    assert given == {"ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "", "ADROIT_OPENAI_ACCOUNT": "codex",
                     "ADROIT_PLAN_ONLY": "1"}                # the last: the run itself knows how it was approved
    assert "ADROIT_ANTHROPIC_ACCOUNT" not in given          # no plan is offered for it
    for approval in ("click", "auto", ""):
        assert runner._plan_only(SimpleNamespace(approval=approval)) == {}
    import inspect
    assert "**_plan_only(job)" in inspect.getsource(runner)  # last in the command's environment: it wins


def test_a_session_approved_for_a_plan_only_is_never_asked_on_an_api_key(monkeypatch) -> None:
    from adroit.orchestrator.model_intake import Intake
    from adroit.ui import accounts
    fresh_choice(monkeypatch)
    session = SimpleNamespace(budget=forms.CAP_USD, model="gpt-6.2-astra", approval="plan")
    service = SimpleNamespace(account=lambda s: None)
    with pytest.raises(ValueError, match="approved for your own plan only.*Nothing was sent"):
        Intake._session_llm(service, "s", session, None, None)           # the plan was turned off since
    accounts.choose("openai", "codex")
    session.model = "claude-opus-5-5"
    with pytest.raises(ValueError, match="approved for your own plan only"):
        Intake._session_llm(service, "s", session, None, None)


# --- the independent audit of the workbench's plan account (2026-12-10) ----------------------------------------------

@pytest.fixture
def survey(tmp_path, monkeypatch):
    """``start(plan)``: a discovery survey with a result left to fetch, opened by a run approved for the plan only
    (its environment says so, ``subscription.plan_only_environment``) or by one with a dollar budget. Offline."""
    def start(plan: bool):
        from adroit.agents.llm import FakeLLMClient
        from adroit.core.config import get_settings
        from adroit.library.experimental import ExperimentalCatalog
        from adroit.orchestrator import constraint_discovery as cd
        from tests.orchestrator.test_constraint_discovery import Web, _abstracts, _model, _proposals, _resolver
        monkeypatch.setattr(get_settings(), "data_dir", tmp_path / "data")
        monkeypatch.setattr(get_settings(), "experimental_library_dir", tmp_path / "private")
        service = cd.Discovery(ExperimentalCatalog(tmp_path / "private"), abstracts=_abstracts, fetch=Web(),
                               resolver=_resolver)
        path, _ = _model(tmp_path)
        if plan:
            monkeypatch.setenv("ADROIT_PLAN_ONLY", "1")
        opened = service.start(str(path), cd.Options(budget=forms.CAP_USD if plan else 1.0, model="gpt-6.2-astra"))
        monkeypatch.delenv("ADROIT_PLAN_ONLY", raising=False)
        service.run(opened.session_id, llm=FakeLLMClient([_proposals(uncertain=True)]))
        return service, opened.session_id
    return start


async def _open_with_a_result_to_fetch(user: User, session: str) -> None:
    """The survey's page, its unclear result taken in by a researcher, so that there is something to resume for."""
    page = "/constraints/discovery?" + urlencode({"session": session})
    await user.open(page)
    user.find(marker="researcher").elements.pop().value = "a researcher"
    user.find(marker="include").click()
    await user.should_see(marker="fetch_panel")
    await user.open(page)


async def test_a_plan_approved_survey_is_resumed_as_that_and_its_job_given_no_key(user: User, tmp_path, monkeypatch,
                                                                                  survey) -> None:
    """The auditor's W1-01 (medium): the resume of a survey approved for the plan had asked "I approve resuming
    within this survey's $10 cap", the plan's count and no amount the person chose, and its job had no approval, so
    it was given the API keys: with the switch off since, up to $10 on the OpenAI key."""
    from adroit.ui import accounts, runner
    service, session = survey(plan=True)
    assert service.budgets.session(session).approval == "plan"          # kept with the survey's budget
    calls = capture(monkeypatch)
    fresh_choice(monkeypatch)
    Tools(monkeypatch)
    build_pages(tmp_path / "runs")
    await _open_with_a_result_to_fetch(user, session)
    await user.should_see("I approve resuming this subscription usage (your ChatGPT plan, through Codex)")
    await user.should_see("billed to no API key")
    await user.should_not_see("I approve resuming within this survey's")
    user.find(marker="approve_resume").click()
    user.find(marker="resume").click()                                  # the switch is off: not on a key
    await user.should_see("approved for your own plan only: turn the plan on")
    assert calls == []
    accounts.choose("openai", "codex")
    user.find(marker="resume").click()
    await user.should_see("Run:")
    [call] = calls
    assert call["command"][:3] == ["constraints", "resume", session] and call["approval"] == "plan"
    assert runner._plan_only(SimpleNamespace(approval=call["approval"]))["OPENAI_API_KEY"] == ""


async def test_a_survey_with_a_dollar_budget_is_resumed_within_it_as_before(user: User, tmp_path, monkeypatch,
                                                                            survey) -> None:
    service, session = survey(plan=False)
    assert service.budgets.session(session).approval == ""
    calls = capture(monkeypatch)
    build_pages(tmp_path / "runs")
    await _open_with_a_result_to_fetch(user, session)
    await user.should_see("I approve resuming within this survey's $1 cap")
    await user.should_not_see("subscription usage")
    user.find(marker="approve_resume").click()
    user.find(marker="resume").click()
    await user.should_see("Run:")
    assert calls[0]["command"][3:5] == ["--budget", "1"] and calls[0]["approval"] == ""


def test_a_run_knows_it_was_approved_for_a_plan_only(monkeypatch) -> None:
    monkeypatch.delenv("ADROIT_PLAN_ONLY", raising=False)
    assert subscription.run_approval() == ""
    monkeypatch.setenv("ADROIT_PLAN_ONLY", "1")
    assert subscription.run_approval() == "plan"
    assert subscription.plan_only_environment()["ADROIT_PLAN_ONLY"] == "1"


async def test_the_batch_switch_brings_the_dollar_budget_back_at_once(user: User, tmp_path, monkeypatch) -> None:
    """The auditor's W1-03: with the plan's box shown, turning "Add to the batch" on had left it on screen until
    the press (a batch's runs take a dollar budget, confirmed again with the batch)."""
    from adroit.ui import accounts
    fresh_choice(monkeypatch)
    Tools(monkeypatch)
    accounts.choose("openai", "codex")
    build_pages(tmp_path / "runs")
    await user.open("/new/track1")
    await user.should_see(PLAN_BOX)
    await user.should_not_see(SPEND_BOX)
    switch = user.find(marker="batch_switch").elements.pop()
    switch.value = True
    await user.should_see(SPEND_BOX)
    await user.should_not_see(PLAN_BOX)
    switch.value = False
    await user.should_see(PLAN_BOX)
    await user.should_not_see(SPEND_BOX)
