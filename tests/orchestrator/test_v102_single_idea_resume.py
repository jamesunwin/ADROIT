"""OB-05 (1.0.2): an interrupted Explain a signal run resumes: its fit is computed again, and its Track 1 plane, about
two hours of a three-hour run, continues from its checkpoints. The engine, the diagnosis, the study and the command
line each carry it. Nothing is computed: the heavy parts are replaced."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from adroit.orchestrator import single_idea as si
from adroit.orchestrator.recovery import diagnose
from adroit.ui import engine


def _interrupted(folder: Path, checkpoint: bool = True) -> list[str]:
    command = ["single-idea", "model.yaml", "--experiment", "CDMS II Si (2013)", "--out", str(folder)]
    if checkpoint:
        (folder / ".track1-checkpoint").mkdir(parents=True)
        (folder / ".track1-checkpoint" / "manifest.json").write_text("{}")
    engine.save(engine.Job(title="interrupted", kind="single-idea", command=command, folder=str(folder),
                           status="cancelled"))
    return command


def test_the_engine_resumes_an_interrupted_explain_a_signal_run(tmp_path) -> None:
    import os
    command = _interrupted(tmp_path)
    job = engine.resume(tmp_path, popen=lambda *a, **k: SimpleNamespace(pid=os.getpid()))
    assert job.kind == "single-idea" and job.status == "running" and job.command == [*command, "--resume"]


def test_the_diagnosis_offers_resume_only_with_a_checkpoint(tmp_path) -> None:
    with_one, without = tmp_path / "a", tmp_path / "b"
    with_one.mkdir(), without.mkdir()
    for folder, checkpoint in ((with_one, True), (without, False)):
        _interrupted(folder, checkpoint)
    kinds = {f: [a.kind for a in diagnose(engine.load(f), [], f).actions] for f in (with_one, without)}
    assert "resume" in kinds[with_one] and "resume" not in kinds[without]


def test_the_study_s_plane_continues_from_its_checkpoints(tmp_path, monkeypatch) -> None:
    seen = []

    class Stop(Exception):
        pass

    def study(*a, **k):
        seen.append(si._RESUME.get())
        raise Stop
    monkeypatch.setattr(si, "_study", study)
    from adroit.parameter_space import simplified
    request = si.SingleIdeaRequest(experiment="CDMS II Si (2013)", spec=simplified.model("vector", 20, 1000),
                                   masses_gev=[10, 40], null_modules=[], literature=False, workers=1)
    for resume in (True, False):
        with pytest.raises(Stop):
            si.run(request, tmp_path / str(resume), resume=resume)
    assert seen == [True, False] and si._RESUME.get() is False

    passed = []
    monkeypatch.setattr(si.track1, "run", lambda *a, **k: passed.append(k.get("resume")) or SimpleNamespace(plots=[]))
    band = [si.BandPoint(m_chi=m, s_hat=1, events_at_unit=1, mu_hat=1, mu_68=(0.5, 1.5), z_local=2,
                         point=si.Point(m_chi=m, m_med=1000, g_chi=0.5), fitted_value=0.5)
            for m in (10, 40)]
    token = si._RESUME.set(True)
    try:
        si._plane(request, None, si.Point(m_chi=20, m_med=1000), band, tmp_path)
    finally:
        si._RESUME.reset(token)
    si._plane(request, None, si.Point(m_chi=20, m_med=1000), band, tmp_path)
    assert passed == [True, False]


def test_the_command_line_passes_resume_and_needs_its_folder(tmp_path, monkeypatch) -> None:
    from adroit.orchestrator import runs
    from adroit.orchestrator.cli import app
    seen = []
    monkeypatch.setattr(runs, "single_idea", lambda request, out, parent, **k: seen.append(k.get("resume"))
                        or (out, "report"))
    model = tmp_path / "model.yaml"
    from adroit.parameter_space import simplified
    import yaml
    model.write_text(yaml.safe_dump(simplified.model("vector", 20, 1000).model_dump(mode="json")))
    refused = CliRunner().invoke(app, ["single-idea", str(model), "--experiment", "CDMS II Si (2013)", "--resume"])
    assert refused.exit_code == 2 and "--resume requires --out" in refused.output
    done = CliRunner().invoke(app, ["single-idea", str(model), "--experiment", "CDMS II Si (2013)", "--resume",
                                    "--out", str(tmp_path / "run")])
    assert done.exit_code == 0, done.output
    assert seen == [True]
