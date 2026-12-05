"""SA-01 (1.0.2): Scan runs the setup shown: axes typed without leaving the field, or a model pasted with focus kept, had
left the setup on screen stale while Scan ran the new inputs; Scan now brings the setup shown up to date first, then
runs it, and the setup also follows the typing. No run is started: the launcher is replaced."""
from __future__ import annotations

import asyncio
import threading
from urllib.parse import urlencode

import pytest
from nicegui import ui
from nicegui.testing import User

from adroit.ui import forms, wizards
from adroit.ui.app import build_pages
from tests.ui.test_auto_approve import capture
from tests.ui.test_model_library import stored


@pytest.fixture
def machine_ready(monkeypatch):
    """The machine's optional data (CRESST-III, the B16 solar model, …) substituted in the real setup check, its other
    items and the real preview kept (the auditor's B2-15: on a machine without them the check blocks the launch, and the test
    had failed for that, not for SA-01)."""
    real = wizards._track1_check

    def checked(*a, **k):
        r = real(*a, **k)
        return r if r is None else r.model_copy(update={"items": [i for i in r.items
                                                                   if i.section not in ("missing", "pending")]})
    monkeypatch.setattr(wizards, "_track1_check", checked)
    return checked


async def test_scan_waits_for_the_setup_of_axes_typed_without_leaving_the_field(user: User, tmp_path, monkeypatch,
                                                                                 machine_ready):
    r = stored()
    calls = capture(monkeypatch)
    build_pages(tmp_path / "runs")
    await user.open("/new/track1?" + urlencode({"catalog": r.reference}))
    await user.should_see("Scan setup: active coordinates", retries=600)
    axes = {e.props.get("label"): e for e in user.find(kind=ui.input).elements}
    axes["x axis"].value = "m_chi:10:100:log:3"          # typed, focus kept: no blur
    axes["y axis"].value = "m_med:100:1000:log:2"
    from adroit.ui import wizards
    real, on_screen = wizards._start, []

    def at_launch(*a, **k):                              # what the page shows as the run starts
        try:
            on_screen.append(bool(user.find(content="6 grid points").elements))
        except AssertionError:
            on_screen.append(False)
        return real(*a, **k)
    monkeypatch.setattr(wizards, "_start", at_launch)
    user.find(marker="run_model_scan").click()
    await user.should_see("Run:", retries=600)
    assert on_screen == [True]                           # the setup shown at launch is the one that runs
    command = " ".join(map(str, calls[0]["command"]))
    assert "m_chi:10:100:log:3" in command and "m_med:100:1000:log:2" in command



async def _typed(user: User, tmp_path):
    build_pages(tmp_path / "runs")
    await user.open("/new/track1?" + urlencode({"catalog": stored().reference}))
    await user.should_see("Scan setup: active coordinates", retries=600)
    axes = {e.props.get("label"): e for e in user.find(kind=ui.input).elements}
    axes["x axis"].value = "m_chi:10:100:log:3"          # typed, focus kept: no blur
    axes["y axis"].value = "m_med:100:1000:log:2"
    return axes


async def _held(event: threading.Event) -> None:
    for _ in range(500):
        if event.is_set():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("the held computation was never reached")


async def test_an_axis_edited_while_the_setup_is_brought_up_to_date_is_not_launched(user: User, tmp_path, monkeypatch,
                                                                                     machine_ready):
    """The auditor's B2-12 (medium): Scan had replaced the inputs captured at the press with those after the setup's refresh,
    so an axis edited while it was worked out ran without another press, beside the press's other choices. Now
    nothing is launched, and the person is asked to press again."""
    calls = capture(monkeypatch)
    axes = await _typed(user, tmp_path)
    entered, release, real = threading.Event(), threading.Event(), forms.review_scan

    def held(*a, **k):
        if a[1] == "m_chi:10:100:log:3":
            entered.set()
            release.wait(20)
        return real(*a, **k)
    monkeypatch.setattr(forms, "review_scan", held)
    user.find(marker="run_model_scan").click()
    await _held(entered)
    axes["x axis"].value = "m_chi:20:200:log:4"           # edited while the press's setup is worked out
    release.set()
    await user.should_see("press Scan again", retries=600)
    assert calls == []


async def test_a_halo_choice_changed_while_the_setup_is_checked_is_not_launched(user: User, tmp_path, monkeypatch,
                                                                                machine_ready):
    """B2-12, during the setup check: a halo treatment chosen while it runs is not joined to the press's run."""
    calls = capture(monkeypatch)
    await _typed(user, tmp_path)
    entered, release = threading.Event(), threading.Event()

    def held(*a, **k):
        entered.set()
        release.wait(20)
        return machine_ready(*a, **k)
    monkeypatch.setattr(wizards, "_track1_check", held)
    user.find(marker="run_model_scan").click()
    await _held(entered)
    treatment = next(iter(user.find(marker="halo-treatment").elements))
    treatment.value = next(k for k in forms.HALO_TRACKS["track1"] if k != treatment.value)
    release.set()
    await user.should_see("press Scan again", retries=600)
    assert calls == []


async def test_a_press_whose_setup_update_is_superseded_still_runs_its_own_fields(user: User, tmp_path, monkeypatch,
                                                                                   machine_ready):
    """Another computation of the setup (the page's first, started by a timer that fires late under load, or a field's
    event) superseded the one Scan started, and the press was refused as if the fields had changed: the halo journeys
    failed so on a loaded machine. With the fields still the press's, it is worked out again and run, once."""
    calls = capture(monkeypatch)
    await _typed(user, tmp_path)
    entered, release, real = threading.Event(), threading.Event(), forms.review_scan

    def held(*a, **k):
        if a[1] == "m_chi:10:100:log:3":
            entered.set()
            release.wait(20)
        return real(*a, **k)
    monkeypatch.setattr(forms, "review_scan", held)
    user.find(marker="run_model_scan").click()
    await _held(entered)
    user.find("x axis").trigger("blur")                  # another computation, the fields unchanged
    release.set()
    await user.should_see("Run:", retries=600)
    assert len(calls) == 1
    command = " ".join(map(str, calls[0]["command"]))
    assert "m_chi:10:100:log:3" in command and "m_med:100:1000:log:2" in command
