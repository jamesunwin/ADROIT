"""Deleting a personal model or a study (the owner, 2026-11-18, the post-review changes item 3): a confirmation
window names what goes; a model's studies go with it; the studies inside a study's folder go with it; every deleted
run's money records are kept; nothing is deleted while a run it touches runs; a deleted model's pages say so."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import pytest
from nicegui.testing import User

from adroit.library.personal import Catalog, MissingRevision
from adroit.orchestrator import annotations as an
from adroit.orchestrator import studies
from adroit.ui import batch, deletion, engine
from adroit.ui.app import build_pages
from tests.orchestrator.test_annotations import _study
from tests.ui.test_model_library import stored


POLL = engine.poll                       # the real poll, for the test that needs a process looked for (MF-01)


@pytest.fixture(autouse=True)
def _jobs_as_recorded(monkeypatch):
    """A job's status as its record says (no process to look for)."""
    monkeypatch.setattr(engine, "poll", lambda folder: engine.load(folder))


def _job(folder: Path, status: str = "completed", command=("track1", "x.yaml")) -> None:
    engine.save(engine.Job(title=f"run {folder.name}", kind=command[0], command=list(command), folder=str(folder),
                           status=status))


def _money(folder: Path) -> None:
    (folder / "paid.jsonl").write_text('{"state": "opened"}\n')
    (folder / "paid.jsonl.held").write_text("mark")
    (folder / "paid_requests.json").write_text("{}")


def _tree(root: Path) -> tuple[Path, Path, Path]:
    """A study with a child, which has its own child, each a workbench run with its money records."""
    parent = Path(_study(root, "parent").folder)
    child = Path(_study(parent / "children", "child").folder)
    grandchild = Path(_study(child / "children", "grandchild").folder)
    studies.record(child, "track1", "study child", parent=parent)
    studies.record(grandchild, "track1", "study grandchild", parent=child)
    for folder in (parent, child, grandchild):
        _job(folder)
        _money(folder)
    return parent, child, grandchild


def _kept(root: Path) -> tuple[Path, dict]:
    [record] = list((root / deletion.DELETED).iterdir())
    return record, json.loads((record / "deleted.json").read_text())


def test_a_study_goes_with_the_studies_inside_it_and_its_money_records_are_kept(tmp_path):
    root = tmp_path / "runs"
    parent, child, grandchild = _tree(root)
    plan = deletion.plan_study(root, parent)
    assert plan.studies == [str(parent), str(child), str(grandchild)] and not plan.running
    deletion.delete_study(root, parent, plan)
    assert not parent.exists() and studies.tree(root) == []
    record, written = _kept(root)
    assert written["studies"] == ["parent", "parent/children/child", "parent/children/child/children/grandchild"]
    for folder in ("parent", "parent/children/child", "parent/children/child/children/grandchild"):
        for name in ("paid.jsonl", "paid.jsonl.held", "paid_requests.json", "job.deleted.json"):
            assert (record / "kept" / folder / name).is_file(), (folder, name)
    assert engine.listing(root)[0] == []                    # a kept job record is not read as a run


def test_a_child_alone_leaves_its_parent_and_its_parent_s_annotation(tmp_path):
    root = tmp_path / "runs"
    parent, child, grandchild = _tree(root)
    an.save(root, parent, an.Annotation(label="keep me"))
    an.save(root, child, an.Annotation(label="mine"))
    an.save(root, grandchild, an.Annotation(label="mine too"))
    deletion.delete_study(root, child, deletion.plan_study(root, child))
    assert parent.exists() and not child.exists()
    assert studies.load(parent).children == []
    assert list(an.load(root)) == ["parent"]


def test_nothing_is_deleted_while_a_run_inside_runs_or_after_the_plan_changed(tmp_path):
    root = tmp_path / "runs"
    parent, child, grandchild = _tree(root)
    _job(grandchild, status="running")
    plan = deletion.plan_study(root, parent)
    assert plan.running == ["run grandchild is running"]
    with pytest.raises(ValueError, match="is running"):
        deletion.delete_study(root, parent, plan)
    _job(grandchild)
    stale = deletion.plan_study(root, child)
    _study(child / "children", "another")
    with pytest.raises(ValueError, match="changed since you confirmed"):
        deletion.delete_study(root, child, stale)
    assert child.exists() and not (root / deletion.DELETED).exists()


def test_only_a_study_in_the_runs_folder_can_be_deleted(tmp_path):
    root = tmp_path / "runs"
    root.mkdir()
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "study.json").write_text("{}")
    for folder in (root, tmp_path / "elsewhere", root / "absent"):
        with pytest.raises(ValueError):
            deletion.plan_study(root, folder)


def test_a_model_goes_with_its_studies_and_its_batch_requests(tmp_path):
    root = tmp_path / "runs"
    r = stored()
    other = stored()
    used = Path(_study(root, "used", models=(r.reference,)).folder)
    nested = Path(_study(used / "children", "nested").folder)
    studies.record(nested, "track1", "study nested", parent=used)
    kept = Path(_study(root, "unrelated", models=(other.reference,)).folder)
    _job(used)
    _money(used)
    prepared = root / "prepared"
    prepared.mkdir()
    batch.add_to_draft(root, ["track1", r.reference, "--out", str(prepared / "out")], prepared, "queued scan")
    plan = deletion.plan_model(root, r.model_id)
    assert plan.studies == [str(used), str(nested)] and plan.batch_items == ["queued scan"] and plan.revisions == 1
    deletion.delete_model(root, r.model_id, plan)
    assert not used.exists() and kept.exists() and batch.draft(root) == []
    with pytest.raises(MissingRevision) as missing:
        Catalog().load(r.reference)
    assert isinstance(missing.value, ValueError) and isinstance(missing.value, FileNotFoundError)
    assert Catalog().load(other.reference).model_id == other.model_id
    record, written = _kept(root)
    assert written["kind"] == "model" and written["model_id"] == r.model_id
    assert (record / "kept" / "used" / "paid.jsonl").is_file()


def test_a_model_used_by_a_running_run_is_not_deleted(tmp_path):
    root = tmp_path / "runs"
    r = stored()
    running = root / "running"
    running.mkdir(parents=True)
    _job(running, status="running", command=("track1", r.reference))
    plan = deletion.plan_model(root, r.model_id)
    assert plan.running == ["run running is running"]
    with pytest.raises(ValueError, match="is running"):
        deletion.delete_model(root, r.model_id, plan)
    assert Catalog().load(r.reference).model_id == r.model_id


async def test_the_studies_page_deletes_a_study_after_its_window(user: User, tmp_path):
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    alone = Path(_study(root, "alone").folder)
    build_pages(root)
    await user.open("/studies?" + urlencode({}))
    assert len(user.find(marker="delete_study").elements) == 4          # one per study listed
    await user.open("/study?" + urlencode({"path": "parent/children/child"}))
    user.find(marker="delete_this_study").click()
    await user.should_see("Delete the study “study child”?")
    await user.should_see("This will also delete the 1 study made from it: study grandchild.")
    await user.should_see(deletion.KEPT_NOTE)
    user.find(marker="delete_cancel").click()
    assert child.exists()
    user.find(marker="delete_this_study").click()
    user.find(marker="delete_confirm").click()
    await user.should_see("Studies")
    assert not child.exists() and parent.exists() and alone.exists()


async def test_the_studies_list_s_delete_opens_the_same_window(user: User, tmp_path):
    root = tmp_path / "runs"
    alone = Path(_study(root, "alone").folder)
    build_pages(root)
    await user.open("/studies")
    user.find(marker="delete_study").click()
    await user.should_see("Delete the study “study alone”?")
    user.find(marker="delete_confirm").click()
    await user.should_see("No studies yet")
    assert not alone.exists()


async def test_the_library_deletes_a_model_and_says_its_studies_go_too(user: User, tmp_path):
    root = tmp_path / "runs"
    r = stored()
    used = Path(_study(root, "used", models=(r.reference,)).folder)
    build_pages(root)
    await user.open("/models?view=personal")
    user.find(marker="delete_model").click()
    await user.should_see(f"Delete the model “{r.spec.name}”?")
    await user.should_see("This will also delete the study made with it (1): study used. Do you want to proceed?")
    user.find(marker="delete_confirm").click()
    await user.should_see("No models yet")
    assert not used.exists()
    await user.open("/models/view?" + urlencode({"reference": r.reference}))
    await user.should_see("Model not found")
    await user.open("/new/track1?" + urlencode({"catalog": r.reference}))
    await user.should_see("no such model revision")
    await user.open("/new/track2?" + urlencode({"catalog": r.reference}))
    await user.should_see("2. What will be searched")


async def test_a_running_study_s_window_only_closes(user: User, tmp_path):
    root = tmp_path / "runs"
    parent, _, grandchild = _tree(root)
    _job(grandchild, status="running")
    build_pages(root)
    await user.open("/study?" + urlencode({"path": "parent"}))
    user.find(marker="delete_this_study").click()
    await user.should_see("It cannot be deleted now: run grandchild is running.")
    await user.should_not_see(marker="delete_confirm")
    assert parent.exists()


# --- the auditor's post-review audit (2026-11-18): the deletion blockers ------------------------------------------------

def _batch_of(root: Path, folder: Path) -> None:
    """A finished batch whose one run was ``folder``."""
    item = batch.BatchItem(title="a batch run", command=["track1", "x.yaml"], folder=str(folder.resolve()),
                           status="completed")
    batch._save(batch.Batch(title="the night's runs", folder=str(root / "batches" / "b1"), created=batch._now(),
                            items=[item], status="completed", finished=batch._now()))


def _paid_batch_run(root: Path, name: str, owner: str) -> Path:
    """A finished paid run (budget $1, $0.07 settled in its own ledger) that a batch launched (``owner``)."""
    import json as _json
    folder = Path(_study(root, name).folder)
    engine.save(engine.Job(title=f"run {name}", kind="idea", command=["idea", "an idea", "--budget", "1"],
                           folder=str(folder), status="completed", owner=owner, attempt="a" * 32))
    rows = [{"id": "r", "state": "reserved", "provider": "anthropic", "model": "claude-opus-5-5", "reserved_usd": 0.2},
            {"id": "r", "state": "settled", "cost_usd": 0.07}]
    (folder / "paid.jsonl").write_text("".join(_json.dumps(r) + "\n" for r in rows))
    return folder


def test_a_batch_s_finished_run_is_deleted_and_the_batch_keeps_its_spending(tmp_path):
    """PR-02's full repair (1.0.2): a run its batch has finished is deleted, its money records kept, and the batch's
    page counts them from there, found by the run's own record (this batch's item as its launcher), not its path: the
    batch's total is unchanged. A run the batch has still to run is not deleted."""
    from adroit.ui import batch_page
    root = tmp_path / "runs"
    batch_folder = root / "batches" / "b1"
    batch_folder.mkdir(parents=True)
    folder = _paid_batch_run(root, "nightly", f"{batch_folder.resolve()}#0#approval")
    item = batch.BatchItem(title="a batch run", command=["idea", "an idea", "--budget", "1"], folder=str(folder.resolve()),
                           budget_usd=1.0, status="completed")
    b = batch.Batch(title="the night's runs", folder=str(batch_folder), created=batch._now(), items=[item],
                    status="completed", finished=batch._now())
    batch._save(b)
    before = batch_page._item_cost(item, root, b, 0)
    assert before.run_usd == pytest.approx(0.07)
    plan = deletion.plan_study(root, folder)
    assert not plan.blocked
    deletion.delete_study(root, folder, plan)
    assert not folder.exists()
    after = batch_page._item_cost(item, root, b, 0)
    assert after.run_usd == pytest.approx(0.07) and "kept money records" in after.note
    other = batch.Batch(title="another", folder=str(root / "batches" / "b2"), created=batch._now(), items=[item],
                        status="completed")
    assert batch_page._item_cost(item, root, other, 0).run_usd is None      # another batch's item: not this run

    queued_folder = _paid_batch_run(root, "tonight", f"{batch_folder.resolve()}#0#approval")
    queued = item.model_copy(update={"folder": str(queued_folder.resolve()), "status": "queued"})
    batch._save(b.model_copy(update={"items": [queued], "status": "running"}))
    plan = deletion.plan_study(root, queued_folder)
    assert plan.blocked and "has still to run it or is running it" in plan.blocked[0]
    with pytest.raises(ValueError):
        deletion.delete_study(root, queued_folder, plan)
    assert queued_folder.exists()


def test_a_publication_cannot_start_while_the_delete_holds_its_studies(tmp_path, monkeypatch):
    """PR-04: the study's publication lock is held from the plan made again to the removal: a writer that tries to
    publish into it meanwhile is refused, and nothing unconfirmed is removed."""
    import threading
    from adroit.core.durable import Busy, publishing
    root = tmp_path / "runs"
    parent, child, grandchild = _tree(root)
    seen = {}
    real = deletion._aside

    def competing(*args, **kwargs):
        def writer():
            try:
                with publishing(child, wait=0):
                    seen["admitted"] = True
            except Busy:
                seen["admitted"] = False
        thread = threading.Thread(target=writer)
        thread.start()
        thread.join()
        return real(*args, **kwargs)
    monkeypatch.setattr(deletion, "_aside", competing)
    deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    assert seen == {"admitted": False} and not parent.exists()


def test_a_study_made_inside_after_the_plan_is_never_removed(tmp_path, monkeypatch):
    """PR-04: a study that appears inside the folder after the plan was made again (before it is moved aside) makes
    the moved tree differ from the plan: everything is moved back, nothing deleted."""
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    real = deletion._aside

    def late_child(root_, record, tops, folders):
        _study(child / "children", "late")
        return real(root_, record, tops, folders)
    monkeypatch.setattr(deletion, "_aside", late_child)
    with pytest.raises(ValueError, match="changed since you confirmed"):
        deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    assert (child / "children" / "late" / "study.json").is_file() and (parent / "study.json").is_file()
    assert not any((root / ".adroit" / "deleting").glob("*/*")) if (root / ".adroit" / "deleting").exists() else True


def test_a_revision_added_after_the_plan_keeps_the_model(tmp_path, monkeypatch):
    """PR-04: the model's revisions are counted again under the library's lock, after the folder is moved aside: one
    more than confirmed puts it back and deletes nothing."""
    root = tmp_path / "runs"
    root.mkdir()
    r = stored()
    plan = deletion.plan_model(root, r.model_id)
    folder = Catalog().root / "models" / r.model_id / "revisions"
    (folder / ("f" * 64 + ".json")).write_text((folder / f"{r.revision_id}.json").read_text())
    real = deletion.plan_model
    monkeypatch.setattr(deletion, "plan_model", lambda *a, **k: real(*a, **k).model_copy(update={"revisions": 1}))
    with pytest.raises(ValueError, match="changed since you confirmed"):
        deletion.delete_model(root, r.model_id, plan)
    assert len(list(folder.glob("*.json"))) == 2


def test_a_delete_refused_at_its_last_check_leaves_no_record_of_a_delete(tmp_path, monkeypatch):
    """A refusal after the plan was made again (the moved tree, or a model's revisions, not the ones confirmed) puts
    everything back and keeps no ``deleted.json``: only a delete that went ahead is recorded."""
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    real = deletion._aside
    monkeypatch.setattr(deletion, "_aside", lambda r, rec, tops, folders: (
        _study(child / "children", "late"), real(r, rec, tops, folders))[1])
    with pytest.raises(deletion.NothingDeleted):
        deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    deleted = root / deletion.DELETED
    assert not deleted.exists() or not any(deleted.iterdir())


def test_while_a_batch_record_cannot_be_read_nothing_is_deleted(tmp_path):
    """PS-04: which runs a damaged batch record holds is not known, so no study is deleted until it is repaired."""
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    (root / "batches" / "b1").mkdir(parents=True)
    _batch_of(root, child)
    (root / "batches" / "b1" / "batch.json").write_text("{")
    plan = deletion.plan_study(root, parent)
    assert plan.blocked and "a batch record cannot be read" in plan.blocked[0]
    with pytest.raises(ValueError, match="cannot be read"):
        deletion.delete_study(root, parent, plan)
    assert child.exists()


def test_a_run_or_publication_begun_inside_before_its_study_record_keeps_the_folder(tmp_path, monkeypatch):
    """PS-05: a run (its job running) or a publication (its lock held) begun inside after the plan, before its study
    record exists, makes the moved tree busy: it is moved back, nothing deleted."""
    import os
    import threading
    from adroit.core.durable import publishing
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    real = deletion._aside
    late = child / "children" / "promotion_new"

    def a_run(r, rec, tops, folders):
        late.mkdir(parents=True)
        engine.save(engine.Job(title="a new promotion", kind="promote", command=["promote"], folder=str(late),
                               status="running", pid=os.getpid()))
        return real(r, rec, tops, folders)
    monkeypatch.setattr(deletion, "_aside", a_run)
    with pytest.raises(deletion.NothingDeleted, match="the run a new promotion"):
        deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    assert (late / "job.json").is_file() and (parent / "study.json").is_file()
    engine.save(engine.load(late).model_copy(update={"status": "completed"}))
    started, release = threading.Event(), threading.Event()

    def writer():
        with publishing(late, wait=0):
            started.set()
            release.wait(10)
    thread = threading.Thread(target=writer)

    def a_publication(r, rec, tops, folders):
        thread.start()
        started.wait(10)
        return real(r, rec, tops, folders)
    monkeypatch.setattr(deletion, "_aside", a_publication)
    try:
        with pytest.raises(deletion.NothingDeleted, match="a publication into"):
            deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    finally:
        release.set()
        thread.join()
    assert late.is_dir() and (parent / "study.json").is_file()


# --- the auditor's post-review recheck 2 (2026-11-18): the move back ---------------------------------------------------

def test_a_path_made_again_during_the_move_keeps_both_and_names_where(tmp_path, monkeypatch):
    """PT-02: a run that makes the old path again in the instant of the move keeps its write there; the study, as it
    was, is kept where it was moved, named in RECOVERY.json; no delete is recorded, and the refusal says where."""
    import json
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    real = deletion._block

    def raced(top):
        (top / "children" / "promotion_new").mkdir(parents=True)          # a run's folder, made in the instant
        (top / "children" / "promotion_new" / "job.json").write_text("{}")
        real(top)
    monkeypatch.setattr(deletion, "_block", raced)
    with pytest.raises(deletion.DeleteStranded, match="kept, as it was, at") as refused:
        deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    [recovery] = list((root / ".adroit" / "deleting").glob("*/RECOVERY.json"))
    stranded = json.loads(recovery.read_text())["stranded"]
    kept = Path(stranded[0]["kept_at"])
    assert stranded[0]["original"] == str(parent) and str(kept) in str(refused.value)
    assert (kept / "study.json").is_file() and (kept / "children" / "child" / "study.json").is_file()
    assert (parent / "children" / "promotion_new" / "job.json").is_file()          # the run's write, kept
    assert not (root / deletion.DELETED).exists() or not any((root / deletion.DELETED).iterdir())


def test_the_placeholder_stops_a_run_making_the_folder_again_and_the_folder_comes_back(tmp_path, monkeypatch):
    """PT-02: while the folder is aside its old path holds the delete's placeholder: a run cannot make the folder
    again (its write fails, loudly); on a refusal the placeholder goes and the folder is moved back whole."""
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    seen = {}

    def busy(moved, folders):
        top = moved[0][0]
        try:
            (top / "children" / "late").mkdir(parents=True, exist_ok=True)
            seen["made"] = True
        except OSError as error:
            seen["made"] = type(error).__name__
        return "a run"
    monkeypatch.setattr(deletion, "_busy", busy)
    with pytest.raises(deletion.NothingDeleted, match="a run began inside it"):
        deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    assert seen["made"] in ("FileExistsError", "NotADirectoryError")
    assert parent.is_dir() and (parent / "study.json").is_file() and (child / "study.json").is_file()


def test_a_finished_delete_leaves_no_placeholder(tmp_path):
    root = tmp_path / "runs"
    parent, _, _ = _tree(root)
    deletion.delete_study(root, parent, deletion.plan_study(root, parent))
    assert not parent.exists() and not parent.is_symlink()


# --- a run that ended without a study (the owner, 2026-11-19: "no option to start over or abandon") -----------------

def _ended(root: Path, name: str = "failed", status: str = "failed") -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    _job(folder, status=status, command=("signal", "x.yaml"))
    _money(folder)
    (folder / "log.txt").write_text("anthropic.APITimeoutError: Request timed out\n")
    return folder


def test_a_run_without_a_study_is_deleted_with_its_folder_and_its_money_records_kept(tmp_path):
    root = tmp_path / "runs"
    folder = _ended(root)
    plan = deletion.plan_run(root, folder)
    assert plan.kind == "run" and plan.runs == [str(folder.resolve())] and plan.studies == [] and not plan.running
    deletion.delete_run(root, folder, plan)
    assert not folder.exists() and not folder.is_symlink() and engine.listing(root) == ([], [])
    record, written = _kept(root)
    assert written["kind"] == "run" and written["runs"] == ["failed"] and written["studies"] == []
    for name in ("paid.jsonl", "paid.jsonl.held", "paid_requests.json", "job.deleted.json"):
        assert (record / "kept" / "failed" / name).is_file(), name
    deleting = root / ".adroit" / "deleting"
    assert not deleting.exists() or not any(deleting.iterdir())


def test_a_running_run_or_one_whose_calculation_is_left_running_is_not_deleted(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    running = _ended(root, "running", status="running")
    plan = deletion.plan_run(root, running)
    assert plan.running == ["run running is running"]
    with pytest.raises(ValueError, match="Wait for it to finish"):
        deletion.delete_run(root, running, plan)
    left = _ended(root, "left")
    engine.save(engine.load(left).model_copy(update={"calculation": 4242}))
    monkeypatch.setattr(engine, "calculation_alive", lambda job: [4242] if job.calculation == 4242 else [])
    plan = deletion.plan_run(root, left)
    assert plan.running and "calculation still runs" in plan.running[0]
    with pytest.raises(ValueError, match="not deleted"):
        deletion.delete_run(root, left, plan)
    assert running.exists() and left.exists() and not (root / deletion.DELETED).exists()


def test_a_run_whose_folder_holds_a_study_is_the_study_s_to_delete(tmp_path):
    root = tmp_path / "runs"
    parent, _, _ = _tree(root)
    with pytest.raises(ValueError, match="delete the study instead"):
        deletion.plan_run(root, parent)
    folder = _ended(root)
    plan = deletion.plan_run(root, folder)
    studies.record(folder, "signal", "published after the plan")        # it became a study after the window opened
    with pytest.raises(ValueError, match="delete the study instead"):
        deletion.delete_run(root, folder, plan)
    assert (folder / "study.json").is_file() and not (root / deletion.DELETED).exists()


def test_only_a_run_in_the_runs_folder_can_be_deleted(tmp_path):
    root = tmp_path / "runs"
    root.mkdir()
    outside = _ended(tmp_path / "elsewhere")
    with pytest.raises(ValueError, match="is not a run in"):
        deletion.plan_run(root, outside)
    with pytest.raises(ValueError, match="is not a run in"):
        deletion.plan_run(root, root)
    (root / "link").symlink_to(outside)
    with pytest.raises(ValueError, match="is a link"):
        deletion.plan_run(root, root / "link")
    assert outside.exists()


def test_a_batch_s_finished_run_without_a_study_is_deleted_with_its_money_kept(tmp_path):
    """PR-02's full repair (1.0.2): a run its batch finished is deleted like any run, its money records kept."""
    root = tmp_path / "runs"
    folder = _ended(root)
    (root / "batches" / "b1").mkdir(parents=True)
    _batch_of(root, folder)
    plan = deletion.plan_run(root, folder)
    assert not plan.blocked
    deletion.delete_run(root, folder, plan)
    assert not folder.exists() and any((root / deletion.DELETED).glob("*/kept/**/paid.jsonl"))


def test_a_run_begun_again_after_the_plan_keeps_its_folder(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    folder = _ended(root)
    plan = deletion.plan_run(root, folder)
    real = deletion._aside

    def resumed_meanwhile(root_, record, tops, folders):           # its record says it runs again, being launched
        engine.save(engine.load(folder).model_copy(update={"status": "running", "pid": 0}))
        return real(root_, record, tops, folders)
    monkeypatch.setattr(deletion, "_aside", resumed_meanwhile)
    with pytest.raises(deletion.NothingDeleted):
        deletion.delete_run(root, folder, plan)
    assert (folder / "job.json").is_file() and (folder / "paid.jsonl").is_file()
    assert not (root / deletion.DELETED).exists() or not any((root / deletion.DELETED).iterdir())


async def test_activity_offers_a_failed_run_its_form_and_deletes_it_after_its_window(user: User, tmp_path):
    root = tmp_path / "runs"
    folder = _ended(root)
    build_pages(root)
    await user.open("/activity")
    await user.should_see("open the form again")
    await user.should_see(marker="not_resumable")
    user.find(marker="delete_run").click()
    await user.should_see("Delete the run “run failed”?")
    await user.should_see(deletion.KEPT_NOTE)
    user.find(marker="delete_cancel").click()
    assert folder.exists()
    user.find(marker="delete_run").click()
    user.find(marker="delete_confirm").click()
    await user.should_see("No runs yet")
    assert not folder.exists()


async def test_the_studies_page_offers_a_run_without_a_study_its_form_and_its_delete(user: User, tmp_path):
    root = tmp_path / "runs"
    folder = _ended(root)
    build_pages(root)
    await user.open("/studies")
    await user.should_see("Runs that ended without a study")
    assert [e.props.get("href") for e in user.find("start over").elements] == ["/new/track2"]
    user.find(marker="delete_run").click()
    await user.should_see("Delete the run “run failed”?")
    user.find(marker="delete_confirm").click()
    await user.should_not_see("Runs that ended without a study")
    assert not folder.exists()


async def test_a_completed_run_and_a_study_get_no_run_delete(user: User, tmp_path):
    root = tmp_path / "runs"
    done = root / "done"
    done.mkdir(parents=True)
    _job(done)
    parent, _, _ = _tree(root)
    _job(parent, status="failed")                    # a failed rerun in a study's folder: the study's delete applies
    build_pages(root)
    await user.open("/activity")
    await user.should_not_see(marker="delete_run")


# --- MF-01 (the auditor's audit of 2026-11-19): a run inside the folder whose calculation outlived its run ---------------

def _orphan(root: Path) -> tuple[Path, Path, subprocess.Popen]:
    """A failed parent run, and inside its folder a failed child run whose calculation still runs: a real process in a
    group of its own, recorded as the child's calculation with its start, as the runner records one."""
    parent = _ended(root, "parent")
    child = parent / "child"
    child.mkdir()
    _job(child, status="failed", command=("signal", "x.yaml"))
    (child / "output.json").write_text("{}")
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], start_new_session=True)
    for _ in range(50):                              # its start as ps reads it, to the second
        started = engine.process_started(process.pid)
        if started:
            break
        time.sleep(0.1)
    engine.save(engine.load(child).model_copy(update={"calculation": process.pid, "calculation_started": started}))
    return parent, child, process


def _stop(process: subprocess.Popen) -> None:
    process.kill()
    process.wait(timeout=10)


def test_a_parent_whose_child_s_calculation_still_runs_is_not_deleted(tmp_path):
    root = tmp_path / "runs"
    parent, child, process = _orphan(root)
    try:
        plan = deletion.plan_run(root, parent)
        assert plan.running and "run child: its calculation still runs" in plan.running[0]
        stale = plan.model_copy(update={"running": []})          # a window opened before the child was orphaned
        with pytest.raises(ValueError, match="calculation still runs"):
            deletion.delete_run(root, parent, stale)
        assert (child / "output.json").is_file() and (parent / "paid.jsonl").is_file()
        assert not (root / deletion.DELETED).exists() or not any((root / deletion.DELETED).iterdir())
    finally:
        _stop(process)
    plan = deletion.plan_run(root, parent)                       # once it has ended, the delete goes ahead
    assert not plan.running
    deletion.delete_run(root, parent, plan)
    assert not parent.exists()


def test_a_calculation_left_running_after_the_plan_keeps_the_folder(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    parent = _ended(root, "parent")
    child = parent / "child"
    child.mkdir()
    _job(child, status="failed", command=("signal", "x.yaml"))
    plan = deletion.plan_run(root, parent)
    assert not plan.running
    real, made = deletion._aside, []

    def orphaned_meanwhile(root_, record, tops, folders):    # the child's calculation outlives its run, now
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], start_new_session=True)
        made.append(process)
        started = 0.0
        for _ in range(50):
            started = engine.process_started(process.pid)
            if started:
                break
            time.sleep(0.1)
        engine.save(engine.load(child).model_copy(update={"calculation": process.pid,
                                                           "calculation_started": started}))
        return real(root_, record, tops, folders)
    monkeypatch.setattr(deletion, "_aside", orphaned_meanwhile)
    try:
        with pytest.raises(deletion.NothingDeleted, match="not deleted: a calculation that still runs, of the run "
                                                          "run child, began inside it meanwhile; look again"):
            deletion.delete_run(root, parent, plan)
        assert (child / "job.json").is_file() and (parent / "paid.jsonl").is_file()
    finally:
        for process in made:
            _stop(process)


def test_a_parent_is_kept_when_polling_finds_its_child_s_runner_gone_and_its_calculation_alive(tmp_path, monkeypatch):
    """The auditor's MF-01 route (``live_child_recovery.py``): the child's runner really exits, ordinary polling marks the
    child failed with its calculation still running, then its parent is deleted from a fresh plan."""
    monkeypatch.setattr(engine, "poll", POLL)                   # processes looked for, as in the workbench
    root = tmp_path / "runs"
    parent = _ended(root, "parent")
    child = parent / "child"
    child.mkdir()
    calculation = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], start_new_session=True)
    runner = subprocess.Popen([sys.executable, "-c", "pass"])
    runner.wait()
    try:
        started = 0.0
        for _ in range(50):
            started = engine.process_started(calculation.pid)
            if started:
                break
            time.sleep(0.1)
        engine.save(engine.Job(title="child", kind="track1", folder=str(child), command=["track1", "x.yaml"],
                               pid=runner.pid, status="running", acknowledged=True, calculation=calculation.pid,
                               calculation_started=started))
        (child / "output.json").write_text("{}")
        closed = engine.poll(child)
        assert closed.status == "failed" and "calculation still runs" in closed.note
        plan = deletion.plan_run(root, parent)
        assert plan.running and "calculation still runs" in plan.running[0]
        with pytest.raises(ValueError, match="calculation still runs"):
            deletion.delete_run(root, parent, plan)
        assert (child / "output.json").is_file() and calculation.poll() is None
    finally:
        _stop(calculation)


def test_a_study_whose_folder_holds_a_run_with_a_live_calculation_is_not_deleted(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    parent, child, _ = _tree(root)
    engine.save(engine.load(child).model_copy(update={"status": "failed", "calculation": 4243}))
    monkeypatch.setattr(engine, "calculation_alive", lambda job: [4243] if job.calculation == 4243 else [])
    plan = deletion.plan_study(root, parent)
    assert plan.running and "its calculation still runs (processes 4243)" in plan.running[0]
    with pytest.raises(ValueError, match="not deleted"):
        deletion.delete_study(root, parent, plan)
    assert parent.exists() and child.exists()


def test_a_calculation_group_not_proven_its_own_is_never_taken_as_ended(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    folder = _ended(root)
    engine.save(engine.load(folder).model_copy(update={"calculation": 4244}))
    monkeypatch.setattr(engine, "calculation_alive", lambda job: [])
    monkeypatch.setattr(engine, "calculation_unproven", lambda job: [4244, 4245] if job.calculation == 4244 else [])
    plan = deletion.plan_run(root, folder)
    assert plan.running and "not proven its own" in plan.running[0]


async def test_activity_refuses_to_delete_a_parent_while_its_child_s_calculation_runs(user: User, tmp_path,
                                                                                     monkeypatch):
    root = tmp_path / "runs"
    parent = _ended(root, "parent")
    child = parent / "child"
    child.mkdir()
    _job(child, status="failed", command=("signal", "x.yaml"))
    engine.save(engine.load(child).model_copy(update={"calculation": 4246}))
    monkeypatch.setattr(engine, "calculation_alive", lambda job: [4246] if job.calculation == 4246 else [])
    build_pages(root)
    await user.open("/activity")
    assert len(user.find(marker="delete_run").elements) == 2      # the parent's card and the child's
    user.find(marker="delete_run").click()                         # each window says why it cannot delete now
    await user.should_see(marker="delete_refused")
    await user.should_see("its calculation still runs (processes 4246)")
    await user.should_not_see(marker="delete_confirm")
    assert parent.exists() and child.exists()


@pytest.mark.parametrize("damage", ["regular", "truncated", "dangling_link", "directory"])
@pytest.mark.parametrize("what", ["study", "run"])
def test_a_money_record_that_cannot_be_kept_refuses_the_delete_and_stays(tmp_path, what, damage):
    """PR-07: a paid ledger that is a link or a directory had been skipped by the keeping and removed with its study,
    the only evidence of a legacy session's spending; now such a delete is refused and the record stays as it was. A
    regular or truncated ledger is kept byte for byte."""
    root = tmp_path / "runs"
    if what == "study":
        folder, _, _ = _tree(root)
    else:
        folder = _ended(root)
    ledger = folder / "paid.jsonl"
    ledger.unlink()
    if damage == "regular":
        ledger.write_text('{"state": "opened"}\n{"state": "settled", "cost": 0.4}\n')
    elif damage == "truncated":
        ledger.write_bytes(b'{"state": "opened"}\n{"state": "sett')
    elif damage == "dangling_link":
        ledger.symlink_to(tmp_path / "gone.jsonl")
    else:
        ledger.mkdir()
        (ledger / "inside").write_text("x")
    plan = deletion.plan_study if what == "study" else deletion.plan_run
    remove = deletion.delete_study if what == "study" else deletion.delete_run
    if damage in ("regular", "truncated"):
        before = ledger.read_bytes()
        remove(root, folder, plan(root, folder))
        record, _ = _kept(root)
        [kept] = [p for p in (record / "kept").rglob("paid.jsonl") if p.parent.name == folder.name]
        assert kept.read_bytes() == before
        return
    with pytest.raises(ValueError, match="paid-call record paid.jsonl .* is not a regular file"):
        plan(root, folder)
    assert folder.is_dir() and (ledger.is_symlink() or ledger.is_dir())
    assert not (root / deletion.DELETED).exists() or not any((root / deletion.DELETED).iterdir())


def test_a_money_record_damaged_after_the_plan_refuses_the_delete_at_its_last_check(tmp_path, monkeypatch):
    """PR-07: damaged after the confirmed plan, the record is refused when the plan is made again; damaged once the
    folder is moved aside, it is found there, and the folder comes back whole."""
    root = tmp_path / "runs"
    folder = _ended(root)
    plan = deletion.plan_run(root, folder)
    (folder / "paid.jsonl").unlink()
    (folder / "paid.jsonl").symlink_to(tmp_path / "gone.jsonl")
    with pytest.raises(ValueError, match="not a regular file"):
        deletion.delete_run(root, folder, plan)
    (folder / "paid.jsonl").unlink()
    (folder / "paid.jsonl").write_text('{"state": "opened"}\n')
    plan = deletion.plan_run(root, folder)
    block = deletion._block

    def damaged(top):                                    # the moved tree's ledger replaced by a link meanwhile
        block(top)
        [moved] = list((root / ".adroit" / "deleting").glob("*/failed/paid.jsonl"))
        moved.unlink()
        moved.symlink_to(tmp_path / "gone.jsonl")
    monkeypatch.setattr(deletion, "_block", damaged)
    with pytest.raises(deletion.NothingDeleted, match="not a regular file"):
        deletion.delete_run(root, folder, plan)
    assert (folder / "job.json").is_file() and (folder / "paid.jsonl").is_symlink()


@pytest.mark.parametrize("when", ["at_the_plan", "after_the_plan"])
def test_a_model_behind_a_linked_models_folder_is_refused_and_kept(tmp_path, when):
    """PR-08: only a linked model folder had been refused; behind a linked ``models`` folder the delete moved and
    removed a folder outside the library. It is refused when planned, and again under the library's lock."""
    root = tmp_path / "runs"
    r = stored()
    library = Catalog().root
    plan = deletion.plan_model(root, r.model_id) if when == "after_the_plan" else None
    elsewhere = tmp_path / "elsewhere"
    (library / "models").rename(elsewhere)
    (library / "models").symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(ValueError, match="is a link; nothing was deleted"):
        if plan is None:
            deletion.plan_model(root, r.model_id)
        else:
            deletion.delete_model(root, r.model_id, plan)
    assert (elsewhere / r.model_id / "revisions").is_dir() and Catalog().load(r.reference).model_id == r.model_id


def test_an_ordinary_model_is_still_deleted(tmp_path):
    root = tmp_path / "runs"
    r = stored()
    deletion.delete_model(root, r.model_id, deletion.plan_model(root, r.model_id))
    assert not (Catalog().root / "models" / r.model_id).exists()


def test_a_file_put_in_the_placeholder_s_place_after_its_check_survives(tmp_path, monkeypatch):
    """PU-01: the cleanup had read the placeholder's bytes, then removed the path, so a file put there between the two
    was removed. The placeholder is now claimed by one rename first; a file put at the old path meanwhile stays."""
    root = tmp_path / "runs"
    folder = _ended(root)
    real = Path.read_bytes

    def read_then_replace(self):
        data = real(self)
        if data == deletion.PLACEHOLDER and not folder.is_dir():
            spare = folder.with_name("spare")
            spare.write_bytes(b"someone else's file")
            os.replace(spare, folder)                   # put in the placeholder's place, just after its check
        return data
    monkeypatch.setattr(Path, "read_bytes", read_then_replace)
    deleted = deletion.delete_run(root, folder, deletion.plan_run(root, folder))
    assert folder.is_file() and real(folder) == b"someone else's file"
    assert deleted.set_aside == []


def test_the_cleanup_removes_only_its_own_placeholder_and_names_what_it_cannot_put_back(tmp_path, monkeypatch):
    top = tmp_path / "study"
    deletion._block(top)
    assert deletion._unblock(top) == "" and not top.exists()          # its own: removed
    top.write_bytes(b"a new run's file")
    assert deletion._unblock(top) == "" and top.read_bytes() == b"a new run's file"   # not its own: put back
    assert [p.name for p in tmp_path.iterdir()] == ["study"]
    real_link = os.link

    def made_meanwhile(src, dst, **kw):                 # something made at the path while it was claimed
        Path(dst).write_bytes(b"made meanwhile")
        return real_link(src, dst, **kw)
    monkeypatch.setattr(os, "link", made_meanwhile)
    left = deletion._unblock(top)
    assert left and Path(left).read_bytes() == b"a new run's file" and top.read_bytes() == b"made meanwhile"


def _inside_any(path: str, folder: Path) -> bool:
    p, f = Path(path).resolve(), folder.resolve()
    return p == f or f in p.parents


def _late_batch(root: Path, folder: Path) -> None:
    """A draft request whose run's folder is ``folder``, for the real batch writer to start."""
    from adroit.ui import batch
    batch.add_to_draft(root, ["track1", "x.yaml", "--out", str(folder / "again")], folder, "the late batch")


def test_a_batch_started_by_the_real_writer_after_the_plan_refuses_the_delete(tmp_path):
    """MF-02: a batch naming the run, started through ``batch.start`` after the confirmed plan, refuses the delete."""
    from types import SimpleNamespace
    from adroit.ui import batch
    root = tmp_path / "runs"
    folder = _ended(root)
    plan = deletion.plan_run(root, folder)
    _late_batch(root, folder)
    batch.start(root, "late", popen=lambda *a, **k: SimpleNamespace(pid=1))
    with pytest.raises(ValueError, match="has still to run it or is running it"):
        deletion.delete_run(root, folder, plan)
    assert (folder / "paid.jsonl").is_file()


@pytest.mark.parametrize("what", ["run", "study"])
def test_no_batch_can_start_between_the_delete_s_last_plan_and_its_removal(tmp_path, monkeypatch, what):
    """MF-02: the delete's batch check had been a snapshot: a batch started between its last plan and the removal read
    its spending from a folder no longer there ($0.10 settled became $0.00). The batch writer now waits for the
    delete: no batch exists while it removes, and the one started meanwhile is made after it."""
    import threading
    from types import SimpleNamespace
    from adroit.ui import batch
    root = tmp_path / "runs"
    folder = _ended(root) if what == "run" else _tree(root)[0]
    plan = (deletion.plan_run if what == "run" else deletion.plan_study)(root, folder)
    _late_batch(root, folder)
    refused: list[str] = []

    def start() -> None:
        try:
            batch.start(root, "late", popen=lambda *a, **k: SimpleNamespace(pid=1))
        except ValueError as error:                      # its only request taken out by the delete (B1-01)
            refused.append(str(error))
    started = threading.Thread(target=start)
    block, during = deletion._block, []

    def meanwhile(top):
        block(top)
        if not started.is_alive() and not during:
            started.start()
            started.join(1.5)
            during.append((started.is_alive(), batch.listing(root)[0]))
    monkeypatch.setattr(deletion, "_block", meanwhile)
    deleted = (deletion.delete_run if what == "run" else deletion.delete_study)(root, folder, plan)
    started.join(10)
    [(waiting, batches)] = during
    assert waiting and batches == []                     # the writer waited: no batch while the delete removed
    # B1-01: the request naming the deleted run is taken out of the draft under the same lock, so the waiting writer,
    # completed, makes no batch whose item would read the deleted run's spending as unknown; the record says so
    assert not started.is_alive()
    assert not any(_inside_any(item.folder, folder) for b in batch.listing(root)[0] for item in b.items)
    assert deleted.batch_items == ["the late batch"] and batch.draft(root) == [] and len(refused) == 1


def _foreign(tmp_path: Path) -> Path:
    other = tmp_path / "another_run"
    other.mkdir()
    (other / "paid.jsonl").write_text('{"state": "settled", "cost": 0.1}\n')
    (other / "job.json").write_text("{}")
    return other


@pytest.mark.parametrize("when", ["before_the_move", "after_the_move"])
def test_a_folder_replaced_by_a_link_moves_nothing_from_what_it_leads_to(tmp_path, monkeypatch, when):
    """MF-03: replaced by a link after the last plan, the moved link had been walked and another run's ledger moved
    into this delete's ``kept/`` before the refusal. Now nothing is moved from what it leads to."""
    root = tmp_path / "runs"
    folder = _ended(root)
    other = _foreign(tmp_path)
    before = {p.name: p.read_bytes() for p in other.iterdir()}
    plan = deletion.plan_run(root, folder)
    real_rename, real_block = os.rename, deletion._block
    if when == "before_the_move":
        def swapped(src, dst, *a, **k):              # the chosen folder becomes a link just before it is moved
            if Path(src) == folder.resolve() and not Path(src).is_symlink():
                real_rename(src, tmp_path / "set_aside")
                os.symlink(other, src)
            return real_rename(src, dst, *a, **k)
        monkeypatch.setattr(deletion.os, "rename", swapped)
    else:
        def swapped_after(top):                      # the moved folder becomes a link once moved aside
            real_block(top)
            [moved] = list((root / ".adroit" / "deleting").glob("*/failed"))
            real_rename(moved, tmp_path / "set_aside")
            os.symlink(other, moved)
        monkeypatch.setattr(deletion, "_block", swapped_after)
    with pytest.raises((deletion.NothingDeleted, deletion.DeleteStranded), match="replaced by a link"):
        deletion.delete_run(root, folder, plan)
    assert {p.name: p.read_bytes() for p in other.iterdir()} == before       # every foreign byte stays
    assert not list(root.rglob("kept"))


def test_an_old_confirmation_does_not_delete_a_new_run_made_at_the_same_path(tmp_path):
    """MF-04: two windows on one run; the first deletes it; a new run (a new attempt) is made at the same path; the
    second window's confirmation, whose title named the first, is refused and the new run kept."""
    root = tmp_path / "runs"
    folder = _ended(root)
    first = deletion.plan_run(root, folder)
    second = deletion.plan_run(root, folder)                 # a second window on the same run
    assert first.identities and first.identities == second.identities
    deletion.delete_run(root, folder, first)
    again = _ended(root)                                     # a new run at the same path
    assert again == folder and deletion.plan_run(root, folder).identities != second.identities
    with pytest.raises(ValueError, match="a different run is at that place now"):
        deletion.delete_run(root, folder, second)
    assert (folder / "job.json").is_file() and (folder / "paid.jsonl").is_file()


def test_a_study_without_an_attempt_is_bound_to_its_folder(tmp_path):
    """MF-04's fallback: a study made at the same path again, with no job's attempt, is a new folder."""
    root = tmp_path / "runs"
    folder = Path(_study(root, "plain").folder)
    plan = deletion.plan_study(root, folder)
    assert list(plan.identities.values())[0].startswith("folder:")
    moved = folder.with_name("plain_elsewhere")
    folder.rename(moved)
    folder.mkdir()
    for f in moved.iterdir():
        (folder / f.name).write_bytes(f.read_bytes()) if f.is_file() else None
    with pytest.raises(ValueError, match="a different run is at that place now"):
        deletion.delete_study(root, folder, plan)
    assert folder.is_dir()


@pytest.mark.parametrize("record, busy", [
    ("null", "cannot be read"), ("[]", "cannot be read"), ("3", "cannot be read"), ('{"title": "half', "cannot be read"),
    ("dead", ""), ("reused", ""), ("launching", "the run"), ("live", "the run")])
def test_the_busy_check_reads_each_job_as_the_engine_does(tmp_path, record, busy):
    """PT-04 (1.0.2): ``_busy`` had read job.json as plain JSON (null, a list or a number raised AttributeError, the
    refusal unnamed), and a live process with another start time read as the run. It reads the engine's typed record
    and its identity rule now; process 0 (being launched) is never probed and counts as running."""
    folder = tmp_path / "run"
    folder.mkdir()
    if record in ("dead", "reused", "launching", "live"):
        pid = {"dead": 2 ** 22 + 12345, "reused": os.getpid(), "launching": 0, "live": os.getpid()}[record]
        started = engine.process_started(os.getpid()) if record == "live" else 1.0 if record == "reused" else 0.0
        engine.save(engine.Job(title="the night's run", kind="track1", command=["track1", "x.yaml"],
                               folder=str(folder), status="running", pid=pid, runner_started=started))
    else:
        (folder / "job.json").write_text(record)
    found = deletion._busy([(folder, folder)], [])
    assert (busy in found) if busy else found == "", found



def test_a_draft_request_for_another_run_is_kept_by_a_delete(tmp_path):
    """B1-01's control: a draft request whose run is elsewhere stays in the draft."""
    from adroit.ui import batch
    root = tmp_path / "runs"
    folder, other = _ended(root), root / "elsewhere"
    other.mkdir()
    batch.add_to_draft(root, ["track1", "x.yaml", "--out", str(other / "out")], other, "another request")
    deleted = deletion.delete_run(root, folder, deletion.plan_run(root, folder))
    assert deleted.batch_items == [] and [x.title for x in batch.draft(root)] == ["another request"]


def _ledger_bytes(folder: Path) -> bytes:
    return (folder / "paid.jsonl").read_bytes()


def test_a_delete_whose_record_cannot_be_written_puts_everything_back(tmp_path, monkeypatch):
    """PU-03 (1.0.2): a failed receipt write after the move had left the placeholder at the old path; now nothing is
    deleted and everything is back."""
    root = tmp_path / "runs"
    folder = _ended(root)
    before = _ledger_bytes(folder)

    def failing(record, deleted):
        raise OSError("disk full (injected)")
    monkeypatch.setattr(deletion, "_write", failing)
    with pytest.raises(deletion.NothingDeleted, match="its record could not be written"):
        deletion.delete_run(root, folder, deletion.plan_run(root, folder))
    assert folder.is_dir() and _ledger_bytes(folder) == before


@pytest.mark.parametrize("where", ["money", "placeholder"])
def test_a_delete_stopped_part_way_records_what_is_where(tmp_path, monkeypatch, where):
    """PU-03: a failed money move, or a failed placeholder removal, had left the placeholder (or a completed delete's
    placeholder) with no record saying so. The state is recorded in INCOMPLETE.json and named; no byte is lost."""
    root = tmp_path / "runs"
    folder = _ended(root)
    before = _ledger_bytes(folder)
    if where == "money":
        monkeypatch.setattr(deletion, "_keep_money", lambda *a, **k: (_ for _ in ()).throw(OSError("injected")))
    else:
        monkeypatch.setattr(deletion, "_unblock", lambda top: (_ for _ in ()).throw(OSError("injected")))
    with pytest.raises(deletion.DeleteIncomplete, match="INCOMPLETE.json") as stopped:
        deletion.delete_run(root, folder, deletion.plan_run(root, folder))
    [record] = list((root / deletion.DELETED).iterdir())
    state = json.loads((record / "INCOMPLETE.json").read_text())
    [entry] = state["folders"]
    assert entry["placeholder_left_at_original"] is True and "injected" in state["stopped_because"]
    if where == "money":                               # stopped before anything was removed: still aside, whole
        assert entry["still_aside"] is True and state["kept"] == []
        assert (Path(entry["moved_aside_to"]) / "paid.jsonl").read_bytes() == before
    else:                                              # removed, its money kept; only the placeholder left
        assert entry["still_aside"] is False and "failed/paid.jsonl" in " ".join(state["kept"])
        assert (record / "kept" / "failed" / "paid.jsonl").read_bytes() == before
    assert str(record / "INCOMPLETE.json") in str(stopped.value)
