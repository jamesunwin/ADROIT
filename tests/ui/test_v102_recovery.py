"""OB-02 (1.0.2): a live call that did not complete (a provider's timeout, a dropped connection, a rate limit) is its
own diagnosis, never "failed" or the inputs' fault; and a failed run's form opens with its request where the form can
take it. Nothing is run."""
from __future__ import annotations

from pathlib import Path

import pytest

from adroit.orchestrator.recovery import diagnose, form_for
from adroit.ui import engine


def _job(folder: Path, command: list[str], returncode: int | None = 1, kind: str = "signal") -> engine.Job:
    folder.mkdir(parents=True, exist_ok=True)
    return engine.Job(title="a run", kind=kind, command=command, folder=str(folder), status="failed",
                      returncode=returncode)


@pytest.mark.parametrize("line", ["openai.APITimeoutError: Request timed out.",
                                  "anthropic.APIConnectionError: Connection error.",
                                  "anthropic.RateLimitError: Error code: 429",
                                  "Signal best fits stopped: the provider call failed (OverloadedError)."])
def test_an_incomplete_live_call_is_its_own_diagnosis(tmp_path, line) -> None:
    job = _job(tmp_path / "run", ["signal", "--experiment", "x"])
    found = diagnose(job, ["fitting…", line], tmp_path / "run")
    assert found.kind == "provider" and "the inputs are not at fault" in found.summary
    assert "the paid ledger says whether it was billed" in found.summary and line in found.evidence


def test_an_ordinary_failure_and_a_refused_input_keep_their_kinds(tmp_path) -> None:
    failed = diagnose(_job(tmp_path / "a", ["signal"]), ["ValueError: a bug"], tmp_path / "a")
    refused = diagnose(_job(tmp_path / "b", ["signal"], returncode=2), ["Invalid value: timed out"], tmp_path / "b")
    assert failed.kind == "failed" and refused.kind == "input"


def test_a_failed_track1_run_s_form_opens_with_its_model(tmp_path) -> None:
    model = tmp_path / "run" / "model.yaml"
    model.parent.mkdir()
    model.write_text("name: m\n")
    assert form_for(_job(tmp_path / "run", ["track1", str(model), "--out", "x"], kind="track1")) == \
        "/new/track1?model=" + str(model).replace("/", "%2F")
    assert form_for(_job(tmp_path / "c", ["track1", "catalog:abc@1"], kind="track1")) == \
        "/new/track1?catalog=catalog%3Aabc%401"
    assert form_for(_job(tmp_path / "s", ["signal", "--experiment", "x"])) == "/new/track2"


@pytest.mark.parametrize("line", ["httpx.HTTPStatusError: Server error '529 ' for url 'https://api.anthropic.com/v1/messages'",
                                  "HTTP 429: too many requests",
                                  "Error code: 529 - {'type': 'error', 'error': {'type': 'overloaded_error'}}",
                                  "the provider timed out after 600 s"])
def test_a_provider_status_in_its_own_context_is_a_provider_failure(tmp_path, line) -> None:
    """B2-14: a status number or a timeout counts where a provider's or HTTP's own words are on its line."""
    found = diagnose(_job(tmp_path / "run", ["signal", "--experiment", "x"]), ["fitting…", line], tmp_path / "run")
    assert found.kind == "provider", line


@pytest.mark.parametrize("noise", ["Working on point 429 of 500", "m_chi = 529 GeV: Ωh² = 0.11",
                                   "reading limits_429.csv", "pdftoppm: page 529 rendered",
                                   "the solver timed out at 1e4 steps; refining with a smaller step"])
def test_a_429_or_529_elsewhere_does_not_displace_a_missing_dependency(tmp_path, noise) -> None:
    """The auditor's B2-14 (medium): OB-02's pattern read a bare 429 or 529 anywhere ("Working on point 429 of 500") as a
    rate limit, and displaced the run's concrete missing-data error with "a live language-model call did not
    complete"."""
    job = _job(tmp_path / "run", ["track1", "m.yaml"], kind="track1")
    found = diagnose(job, [noise, "FileNotFoundError: required CRESST data not installed"], tmp_path / "run")
    assert found.kind == "dependency" and "missing on this machine" in found.summary, (noise, found)


@pytest.mark.parametrize("kind, label", [("track1", "Resume constraining the model"),
                                         ("single-idea", "Resume explaining the signal")])
@pytest.mark.parametrize("checkpoint", [True, False])
async def test_the_live_view_offers_resume_for_each_resumable_workflow(user, tmp_path, kind, label, checkpoint):
    """The interruption audit's IR-02 (low): an interrupted Explain a signal run could be resumed from its Activity card
    but its live view had no Resume (only Constrain a model's had). Each resumable workflow's live view offers it, with
    its own label, where a scientific checkpoint was kept, and not otherwise."""
    from urllib.parse import urlencode
    from adroit.ui.app import build_pages
    root = build_pages(tmp_path / "runs")
    folder = root / "stopped"
    folder.mkdir(parents=True)
    if checkpoint:
        (folder / ".track1-checkpoint").mkdir()
        (folder / ".track1-checkpoint/manifest.json").write_text("{}")
    engine.save(engine.Job(title="AUDIT interrupted", kind=kind, command=[kind], folder=str(folder),
                           status="cancelled"))
    await user.open("/live?" + urlencode({"path": "stopped"}))
    await user.should_see("AUDIT interrupted")
    if checkpoint:
        await user.should_see(label)
    else:
        await user.should_not_see(marker="live_resume")
