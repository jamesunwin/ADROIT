"""OT-14 (1.0.2, the owner's request of 2026-11-25): a study is named when it is started. An optional "Study name" on
each run form (and ``--name`` on the commands) is the job's and the study's title from its start, and a safe form of
it the folder's; without one, the model's name (or, for Signal best fits, the experiment), never "idea" or "model".
A name changes no calculation."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from nicegui.testing import User
from typer.testing import CliRunner

from adroit.orchestrator import cli
from adroit.ui import engine, forms
from adroit.ui.app import build_pages
from tests.ui.test_model_approval import launches, workspace


@pytest.mark.parametrize("name, model, fallback, title", [
    ("  My study  ", "catalog:singlet@3", "x", "My study"),
    ("", "catalog:singlet@3", "x", "singlet"),
    ("", "models/axial_zprime.yaml", "x", "axial_zprime"),
    ("", "name: typed model\nfields: []\n", "x", "typed model"),
    ("", "", "LZ extended window (2026)", "LZ extended window (2026)")])
def test_a_study_s_title_is_its_name_else_its_model_s(name, model, fallback, title) -> None:
    assert forms.study_title(name, model, fallback) == title


@pytest.mark.parametrize("named", ["Axial LZ check", ""])
async def test_explain_a_signal_names_its_job_and_folder(user: User, tmp_path, monkeypatch, named) -> None:
    """It had started every job as "idea" (folder single_idea_idea_…, a running row reading "idea")."""
    root, _, spec = workspace(tmp_path)
    calls = launches(monkeypatch)
    build_pages(root)
    await user.open("/new/single")
    user.find("the model (YAML, with coupling values)").elements.pop().value = yaml.safe_dump(
        spec.model_dump(mode="json"))
    user.find(marker="study_name").elements.pop().value = named
    user.find("Run the study").click()
    await user.should_see("Run:")
    command, folder, title = calls[0]
    expected = named or spec.name
    assert title == expected and engine.load(folder).title == expected
    assert not Path(folder).name.startswith("single_idea_idea_") and forms.slug(expected)[:20] in Path(folder).name
    assert (command[command.index("--name") + 1] == named) if named else "--name" not in command


@pytest.mark.parametrize("command", ["track1", "signal", "single-idea"])
def test_each_command_takes_a_name(command) -> None:
    assert "--name" in CliRunner().invoke(cli.app, [command, "--help"]).output


def test_a_named_track1_run_is_titled_and_foldered_by_its_name(tmp_path, monkeypatch) -> None:
    """The command line: --name is the study's title, and a safe form of it the default folder's stem (the workbench
    passes a folder of its own, with the date and an identifier, so names may repeat: ``forms.new_folder``)."""
    import json
    from adroit.core.config import get_settings
    monkeypatch.setattr(get_settings(), "runs_dir", tmp_path / "runs")
    done = CliRunner().invoke(cli.app, ["track1", "--portal", "higgs_portal_scalar", "--x", "m_chi:100:200:lin:2",
                                        "--y", "g_chi:0.0001:0.001:log:2", "--halo", "published", "--profile", "none",
                                        "--name", "My portal scan"])
    assert done.exit_code == 0, done.output
    [folder] = list((tmp_path / "runs").iterdir())
    assert folder.name == "track1_My_portal_scan"
    assert json.loads((folder / "study.json").read_text())["title"] == "My portal scan"


def test_a_repeated_name_gets_a_folder_of_its_own(tmp_path) -> None:
    a = forms.new_folder(tmp_path, "single_idea", forms.study_title("Same name"))
    b = forms.new_folder(tmp_path, "single_idea", forms.study_title("Same name"))
    assert a != b and a.name.startswith("single_idea_Same_name_") and b.name.startswith("single_idea_Same_name_")
