"""OR-05 (1.0.3): the home page's plan account (``ui.accounts``): the tool's sign-in, then its switch. The tools are
stood in for (``tests.agents.test_v103_subscription.Tools``): none is started, and no sign-in is."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from adroit.agents import subscription
from adroit.core.config import get_settings
from tests.agents.test_v103_subscription import Tools, fresh_choice

SWITCH = "Use your ChatGPT plan for OpenAI's models, through Codex"
BUTTON = "Sign in to use your ChatGPT plan for OpenAI's models"
SIGNED_IN = "Codex 0.172.0: signed in to your ChatGPT plan"


@pytest.fixture
def home(user, monkeypatch, tmp_path):
    """The home page with the tools stood in for; ``open(**tools)`` opens it, and gives the tools and the sign-ins
    started (each a stand-in that is never a process)."""
    from adroit.ui import accounts
    from adroit.ui.app import build_pages
    fresh_choice(monkeypatch)
    monkeypatch.setattr(accounts, "POLL_S", 0.01)
    monkeypatch.setattr(subscription, "_SIGN_INS", {})
    started, stopped = [], []

    def spawn(command):
        process = SimpleNamespace(command=command, ended=None, poll=lambda: process.ended)
        started.append(process)
        return process
    monkeypatch.setattr(subscription, "_spawn", spawn)
    monkeypatch.setattr(subscription, "_stop_group", lambda process: stopped.append(process))

    async def open_(**tools):
        stood_in = Tools(monkeypatch, **tools)
        build_pages(tmp_path / "runs")
        await user.open("/")
        return stood_in
    return SimpleNamespace(open=open_, started=started, stopped=stopped, user=user)


async def test_signed_in_the_switch_is_shown_and_takes_the_choice_for_the_workbench_s_runs(home) -> None:
    from adroit.core import config
    user = home.user
    await home.open()
    await user.should_see(SWITCH)
    await user.should_see(SIGNED_IN)                           # the tool's own words for its sign-in
    await user.should_see("billed to no API key")
    await user.should_not_see(BUTTON)
    await user.should_not_see("Anthropic")                     # no control for it, and no word of its tool (the
    await user.should_not_see("Claude Code")                   # owner, 2026-12-09: offered nowhere)
    control = user.find(marker="account_openai").elements.pop()
    assert control.value is False and get_settings().openai_account == "api"
    control.value = True
    assert get_settings().openai_account == "codex" and os.environ["ADROIT_OPENAI_ACCOUNT"] == "codex"
    assert config.run_environment()["ADROIT_OPENAI_ACCOUNT"] == "codex"          # what a run it starts is given
    control.value = False
    assert get_settings().openai_account == "api" and os.environ["ADROIT_OPENAI_ACCOUNT"] == "api"
    assert home.started == []


async def test_not_signed_in_only_the_sign_in_button_is_shown_and_it_starts_the_tool_s_own_sign_in(home) -> None:
    """The owner, 2026-12-10: a button that takes the person to the sign-in in their browser, and the switch only
    once they are signed in. The sign-in is Codex's own command; the switch is never turned on for them."""
    user = home.user
    tools = await home.open(codex_status="Not logged in")
    await user.should_see(BUTTON)
    await user.should_see("ADROIT never sees or stores the sign-in")
    await user.should_not_see(SWITCH)
    await user.should_not_see("Waiting for you to sign in")
    user.find(marker="sign_in_codex").click()
    await user.should_see("Waiting for you to sign in to Codex in your browser")
    await user.should_not_see(BUTTON)
    assert [p.command for p in home.started] == [["codex", "login"]]
    tools.codex_status = "Logged in using ChatGPT"             # the person signs in, in their browser
    await user.should_see(SWITCH)
    await user.should_see(SIGNED_IN)
    await user.should_not_see(BUTTON)
    await user.should_not_see("Waiting for you to sign in")
    assert user.find(marker="account_openai").elements.pop().value is False
    assert get_settings().openai_account == "api"              # signing in chooses nothing
    assert home.stopped == home.started and not subscription.signing_in("codex")


async def test_a_sign_in_cancelled_or_ended_unfinished_brings_the_button_back(home) -> None:
    user = home.user
    await home.open(codex_status="Not logged in")
    await user.should_see(BUTTON)
    user.find(marker="sign_in_codex").click()
    await user.should_see("Waiting for you to sign in")
    user.find(marker="cancel_sign_in_codex").click()
    await user.should_see("The sign-in was cancelled. Codex 0.172.0: not signed in")
    await user.should_see(BUTTON)
    await user.should_not_see(SWITCH)
    assert home.stopped == home.started and len(home.started) == 1
    user.find(marker="sign_in_codex").click()                  # again: the tool's sign-in ends by itself, unfinished
    await user.should_see("Waiting for you to sign in")
    home.started[-1].ended = 1
    await user.should_see("The sign-in was not completed. Codex 0.172.0: not signed in")
    await user.should_see(BUTTON)
    assert len(home.started) == 2


async def test_signed_in_the_person_can_sign_the_tool_out_again_after_being_asked(home) -> None:
    """The owner, 2026-12-10: a way to sign out. It is Codex's own sign-out, for the whole machine, so it is asked
    first; the switch goes off and is hidden with it, and the sign-in button is back."""
    user = home.user
    tools = await home.open()
    await user.should_see(SWITCH)
    await user.should_see(marker="sign_out_codex")
    user.find(marker="account_openai").elements.pop().value = True
    assert get_settings().openai_account == "codex"
    user.find(marker="sign_out_codex").click()
    await user.should_see("for everything that uses it, not only ADROIT")
    assert ["codex", "logout"] not in [c.command for c in tools.calls]        # nothing until it is confirmed
    user.find(marker="confirm_sign_out_codex").click()
    await user.should_see(BUTTON)
    await user.should_not_see(SWITCH)
    await user.should_not_see(SIGNED_IN)
    await user.should_not_see(marker="sign_out_codex")
    assert ["codex", "logout"] in [c.command for c in tools.calls]
    assert get_settings().openai_account == "api" and os.environ["ADROIT_OPENAI_ACCOUNT"] == "api"


async def test_not_signed_in_there_is_no_sign_out(home) -> None:
    await home.open(codex_status="Not logged in")
    await home.user.should_see(BUTTON)
    await home.user.should_not_see(marker="sign_out_codex")      # the button (its dialog, closed, holds the words)


async def test_without_the_tool_the_button_says_it_is_not_installed_and_starts_nothing(home) -> None:
    user = home.user
    await home.open(installed=())
    await user.should_see(BUTTON)
    await user.should_not_see(SWITCH)
    user.find(marker="sign_in_codex").click()
    await user.should_see("Codex: not installed")
    assert home.started == []


async def test_a_plan_chosen_and_signed_out_keeps_its_switch_so_that_it_can_be_turned_off(home) -> None:
    from adroit.ui import accounts
    user = home.user
    accounts.choose("openai", "codex")
    await home.open(codex_status="Not logged in")
    await user.should_see(SWITCH)
    await user.should_see("Codex 0.172.0: not signed in")
    await user.should_see(BUTTON)
    assert user.find(marker="account_openai").elements.pop().value is True     # never changed for the person


async def test_no_test_asks_the_person_s_own_tool_or_starts_its_sign_in(user, tmp_path) -> None:
    """Without a stand-in, the home page finds no tool (``tests/conftest``): the person's own Codex is not run."""
    from adroit.ui.app import build_pages
    build_pages(tmp_path / "runs")
    await user.open("/")
    await user.should_see(BUTTON)
    await user.should_not_see(SWITCH)
    assert subscription.status("codex").installed is False
    with pytest.raises(OSError, match="no sign-in is started by a test"):
        subscription._spawn(["codex", "login"])
    with pytest.raises(AssertionError, match="signed the person's own tool out"):
        subscription.sign_out("codex")


async def test_there_is_no_accounts_page_and_no_link_to_one(user, tmp_path) -> None:
    from adroit.ui.app import build_pages
    build_pages(tmp_path / "runs")
    await user.open("/about")
    await user.should_not_see("Accounts")
    assert (await user.http_client.get("/accounts")).status_code == 404
