"""OT-01 (1.0.2), the pages: the model builder's plane opens Track 1's form filled in (m_med's coordinate and the
axes), Scan runs it with --tie; the form's paid panel starts the proposal as a run of its own. No run is started:
the launcher is replaced; no paid request is sent."""
from __future__ import annotations

from urllib.parse import urlencode

from nicegui.testing import User

from adroit.ui import engine, outcomes
from adroit.ui.app import build_pages
from tests.parameter_space.test_v102_generic_plane import approved, higgsed_b_minus_l, spec  # noqa: F401
from tests.ui.test_auto_approve import capture
from tests.ui.test_v102_scan_setup import machine_ready  # noqa: F401


def test_a_finished_proposal_s_run_opens_the_form_with_it(tmp_path) -> None:
    from adroit.orchestrator.plane_choice import PlaneChoice
    folder = tmp_path / "runs" / "plane"
    folder.mkdir(parents=True)
    choice = PlaneChoice(choice_id="c" * 16, session_id="s" * 32, reference="catalog:m@r", model="claude-opus-5-5",
                         tie="BmL", x="m_med:100:5000:log:20", y="m_chi:10:3000:log:20", reason="its resonance band",
                         created_at="2026-11-29T00:00:00+00:00")
    (folder / "plane.json").write_text(choice.model_dump_json())
    job = engine.Job(title="plane", kind="models", folder=str(folder), status="completed", returncode=0,
                     command=["models", "plane", "s" * 32, "catalog:m@r", "--budget", "1", "--out", str(folder)])
    out = outcomes.outcome(tmp_path / "runs", folder, job)
    assert out.output == "plane_choice" and "m_med is BmL" in out.detail and "its resonance band" in out.detail
    assert out.primary.target.startswith("/new/track1?") and "tie=BmL" in out.primary.target


async def test_the_form_opens_with_the_plane_and_scan_runs_its_tie(user: User, tmp_path, monkeypatch, approved,  # noqa: F811
                                                                   machine_ready) -> None:  # noqa: F811
    _, _, reference = approved
    calls = capture(monkeypatch)
    build_pages(tmp_path / "runs")
    await user.open("/new/track1?" + urlencode({"catalog": reference, "tie": "BmL", "x": "m_med:100:5000:log:3",
                                                "y": "m_chi:10:3000:log:2"}))
    await user.should_see("Scan setup: active coordinates", retries=600)
    tie = next(iter(user.find(marker="tie").elements))
    assert tie.value == "BmL"
    await user.should_see("m_BmL (GeV) (m_med)")
    user.find(marker="run_model_scan").click()
    await user.should_see("Run:", retries=600)
    command = calls[0]["command"]
    assert command[command.index("--tie") + 1] == "BmL" and "m_med:100:5000:log:3" in " ".join(command)


async def test_the_form_s_paid_panel_starts_the_proposal_as_its_own_run(user: User, tmp_path, monkeypatch,  # noqa: F811
                                                                       approved) -> None:  # noqa: F811
    _, _, reference = approved
    calls = capture(monkeypatch)
    build_pages(tmp_path / "runs")
    await user.open("/new/track1?" + urlencode({"catalog": reference}))
    await user.should_see("Let the model builder choose the plane (paid)")
    next(iter(user.find(marker="plane_choice_approve").elements)).value = True       # the panel's own box
    user.find(marker="start_plane_choice").click()
    await user.should_see("Run:", retries=200)
    command = calls[0]["command"]
    assert command[:2] == ["models", "plane"] and command[3] == reference and "--budget" in command
