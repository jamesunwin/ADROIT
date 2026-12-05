"""B34-01 to B34-03 (1.0.2; the combined audit of batches 3 and 4): one press of a paid launching button starts one
funded run. Two presses delivered before the page navigates had made two intake or check sessions, each with its own
cap. A press the form refuses (no approval, no suggestion) leaves it usable: corrected, a press starts the run. The
launcher is replaced; no paid request is sent."""
from __future__ import annotations

from urllib.parse import urlencode

import pytest
from nicegui import ui
from nicegui.testing import User

from adroit.agents.llm import FakeLLMClient
from adroit.core.config import get_settings
from adroit.orchestrator.record_check import RecordChecker
from adroit.ui import submission
from adroit.ui.app import build_pages
from tests.orchestrator.test_record_check import verdict
from tests.parameter_space.test_v102_generic_plane import approved, spec  # noqa: F401
from tests.private_limit_fixtures import fixture
from tests.ui.test_auto_approve import capture


def _held_navigation(monkeypatch) -> list[str]:
    """The page kept in place, as a browser whose navigation has not arrived yet."""
    targets: list[str] = []
    monkeypatch.setattr(submission.ui.navigate, "to", lambda url: targets.append(url))
    return targets


async def test_the_plane_proposal_starts_once_and_a_refused_press_leaves_it_usable(user: User, tmp_path, monkeypatch,
                                                                                  approved) -> None:  # noqa: F811
    _, _, reference = approved
    calls = capture(monkeypatch)
    _held_navigation(monkeypatch)
    build_pages(tmp_path / "runs")
    await user.open("/new/track1?" + urlencode({"catalog": reference}))
    await user.should_see("Let the model builder choose the plane (paid)")
    button = user.find(marker="start_plane_choice")
    button.click()                                         # refused: the spend is not approved
    assert calls == []
    next(iter(user.find(marker="plane_choice_approve").elements)).value = True
    button.click()
    button.click()                                         # before the page has moved: starts nothing more
    assert len(calls) == 1 and calls[0]["command"][:2] == ["models", "plane"]


@pytest.mark.parametrize("suggestion", [False, True])
async def test_a_record_check_starts_once_and_a_refused_press_leaves_it_usable(user: User, tmp_path, monkeypatch,
                                                                              suggestion) -> None:
    catalog, r = fixture(tmp_path / "record")
    monkeypatch.setattr(get_settings(), "experimental_library_dir", catalog.root)
    service = RecordChecker(catalog, search=lambda q, n: [], lookup=lambda refs: {})
    if suggestion:                                         # a check back to the researcher, with a suggestion form
        earlier = service.start(r.reference, "limit", 1.0, retries=0)
        assert service.run(earlier.session_id, llm_for=lambda _: FakeLLMClient([verdict(False)])).status == "needs_you"
    calls = capture(monkeypatch)
    _held_navigation(monkeypatch)
    build_pages(tmp_path / "runs")
    await user.open("/experiments/view?" + urlencode({"reference": r.reference}))
    await user.should_see("Or have a language model check it instead (paid)")
    for box in user.find(kind=ui.checkbox).elements:
        if box.text == "I approve this spend":
            box.value = True
    if suggestion:
        button = user.find(marker="apply_suggestion")
        button.click()                                     # refused: no suggestion written
        assert calls == []
        user.find(marker="suggestion").type("Read the original numerical table")
    else:
        button = user.find(marker="start_model_check")
        button.click()                                     # refused: the model's check not chosen
        assert calls == []
        next(iter(user.find(marker="model_check_consent").elements)).value = True
    button.click()
    button.click()
    assert len(calls) == 1 and calls[0]["command"][:2] == ["experiments", "check"]
