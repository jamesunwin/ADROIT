"""What a promotion made, said on its run's page (the owner, 2026-11-19: three promotions of an inelastic candidate
made no study, and each page said "Promotion complete. Each promoted model is its own study"; a paid one had not asked
the model builder, without saying so)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from typer.testing import CliRunner

from adroit.orchestrator import cli, promote, signal
from adroit.orchestrator.preflight import JOB_OUTPUT
from adroit.ui import engine, outcomes

SI = "CDMS II Si (2013)"
INELASTIC = "O1v@1000,d=300"              # isovector: refused (an isoscalar one is promoted since OB-12)


def _parent(tmp_path: Path) -> Path:
    """A Signal-best-fits run whose only candidate is inelastic, which no completion reproduces."""
    request = signal.SignalRequest(experiment=SI, null_modules=[], toys=200, leaders=1, candidates=[
        signal.Candidate(label=INELASTIC, card_id="O1", isospin="v", mass_gev=1000.0, splitting_kev=300.0)])
    parent = tmp_path / "runs" / "signal_run"
    parent.mkdir(parents=True)
    (parent / "result.json").write_text(signal.run(request).model_dump_json())
    return parent


def _job(root: Path, parent: Path, status: str = "completed") -> tuple[Path, engine.Job]:
    folder = parent / "children" / "promotion_job"
    folder.mkdir(parents=True)
    job = engine.Job(title="promote", kind="promotion", command=["promote", str(parent), INELASTIC], folder=str(folder),
                     status=status, returncode=0 if status == "completed" else None)
    return folder, job


def _record(parent: Path, folder: Path, children: int, undetermined: dict[str, str]) -> Path:
    from adroit.orchestrator.runs import promotion_record
    record = promotion_record(parent, [INELASTIC])          # the record the job's command names (MF-11)
    made = [promote.Child(label="O1s@10", model=f"model_{i}", origin="simplified completion",
                          folder=str(parent / "children" / f"model_{i}")) for i in range(children)]
    for child in made:                                     # each made study's record, as a promotion writes one
        Path(child.folder).mkdir(parents=True, exist_ok=True)
        (Path(child.folder) / "study.json").write_text("{}")
    record.write_text(promote.Promotion(parent=str(parent), labels=["O1s@10"], children=made,
                                        undetermined=undetermined).model_dump_json())
    (folder / JOB_OUTPUT).write_text(json.dumps({"path": str(record.resolve()),
                                                 "sha256": hashlib.sha256(record.read_bytes()).hexdigest()}))
    return record


def test_a_promotion_that_made_no_study_says_so_with_why(tmp_path):
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent)
    _record(parent, folder, 0, {INELASTIC: "inelastic (δ = 300 keV): the simplified completions are elastic"})
    out = outcomes.promotion_outcome(root, folder, job)
    assert out.headline == "Promotion complete: no study was made"
    assert "No candidate could be studied. O1v@1000,d=300: inelastic (δ = 300 keV)" in out.detail
    assert out.primary.label == "Back to the signal study" and out.primary.target == "/study?path=signal_run"
    assert "Each promoted model is its own study" not in out.detail


def test_a_promotion_that_made_studies_counts_them_and_names_what_has_none(tmp_path):
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent)
    _record(parent, folder, 2, {"O1v@10": "isovector: no computable simplified completion produces it"})
    out = outcomes.promotion_outcome(root, folder, job)
    assert out.headline == "Promotion complete: 2 studies made"
    assert out.detail.startswith("2 studies, each listed under the signal study. Without a study: O1v@10: isovector")
    assert out.primary.label == "Open the signal study and its promoted studies"


def test_a_promotion_whose_record_cannot_be_read_claims_no_study(tmp_path):
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent)
    out = outcomes.promotion_outcome(root, folder, job)                       # an older run: no record named
    assert out.headline == "Promotion complete" and "cannot be read here" in out.detail
    assert "Each promoted model is its own study" not in out.detail
    record = _record(parent, folder, 1, {})
    record.write_text(record.read_text().replace("model_0", "model_9"))       # replaced since the run wrote it
    out = outcomes.promotion_outcome(root, folder, job)
    assert "its record has changed since this run wrote it" in out.detail


def test_an_unfinished_promotion_is_said_as_before(tmp_path):
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent, status="running")
    out = outcomes.promotion_outcome(root, folder, job)
    assert out.output == "none" and out.primary is None


def test_the_promote_command_names_its_record_and_says_the_builder_was_not_asked(tmp_path, monkeypatch):
    parent = _parent(tmp_path)
    job_folder = parent / "children" / "promotion_job"
    job_folder.mkdir(parents=True)
    monkeypatch.setenv("ADROIT_JOB_FOLDER", str(job_folder))
    done = CliRunner().invoke(cli.app, ["promote", str(parent), INELASTIC, "--toys", "200", "--grid", "4",
                                        "--mass-points", "2"])
    assert done.exit_code == 0, done.output
    made, without, why = outcomes.promoted(job_folder)
    assert (made, why) == (0, "") and without[INELASTIC].startswith("inelastic (δ = 300 keV)")
    assert "model builder was not asked" not in without[INELASTIC]            # no budget: the builder is not in play
    job = engine.Job(title="promote", kind="promotion", command=["promote", str(parent), INELASTIC],
                     folder=str(job_folder), status="completed", returncode=0)
    assert outcomes.promotion_outcome(tmp_path / "runs", job_folder, job).headline == \
        "Promotion complete: no study was made"


def test_with_a_budget_an_inelastic_candidate_says_the_builder_was_not_asked(tmp_path):
    parent = _parent(tmp_path)

    class NeverCalled:
        """A stand-in for the budgeted client: the builder must not be asked for an inelastic candidate."""
        def complete_structured(self, *args, **kwargs):
            raise AssertionError("the model builder was asked")

    out = promote.promote(parent, [INELASTIC], {"toys": 200, "grid": 4, "masses": 2}, llm=NeverCalled())
    assert out.children == []
    assert out.undetermined[INELASTIC].endswith(
        "the model builder was not asked: it is asked only for an elastic candidate with the card's own couplings")
    assert "the model builder was not asked" in promote.report(out)


# --- MF-11 (1.0.2): the record is the one this job's publication wrote ---------------------------------------------

def _pointer(folder: Path) -> dict:
    return json.loads((folder / JOB_OUTPUT).read_text())


def test_a_record_published_again_after_the_command_reported_is_not_read_as_this_run_s(tmp_path, monkeypatch):
    """The pointer had hashed the file after ``runs.promote`` returned: a coherent record published meanwhile was then
    named as this run's ("1 study made" where it made none). It now names the digest its own publication wrote."""
    from adroit.orchestrator import runs
    parent = _parent(tmp_path)
    job_folder = parent / "children" / "promotion_job"
    job_folder.mkdir(parents=True)
    monkeypatch.setenv("ADROIT_JOB_FOLDER", str(job_folder))
    real = runs.promote_published

    def then_another(*a, **k):                            # another coherent publication just after this one
        out = real(*a, **k)
        record = runs.promotion_record(parent, [INELASTIC])
        other = promote.Promotion.model_validate_json(record.read_bytes()).model_copy(update={"children": [
            promote.Child(label="O1s@10", model="model_x", origin="simplified completion",
                          folder=str(parent / "children" / "model_x"))]})
        record.write_text(other.model_dump_json(indent=1))
        return out
    monkeypatch.setattr(runs, "promote_published", then_another)
    done = CliRunner().invoke(cli.app, ["promote", str(parent), INELASTIC, "--toys", "200", "--grid", "4",
                                        "--mass-points", "2"])
    assert done.exit_code == 0, done.output
    job = engine.Job(title="promote", kind="promotion", command=["promote", str(parent), INELASTIC],
                     folder=str(job_folder), status="completed", returncode=0)
    made, _, why = outcomes.promoted(job_folder, job)
    assert made is None and "changed since this run wrote it" in why


def test_the_record_is_read_once_and_decoded_from_the_checked_bytes(tmp_path, monkeypatch):
    """A record replaced between the check and the read had been read as this run's."""
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent)
    record = _record(parent, folder, 0, {INELASTIC: "inelastic: no completion"})
    other = record.read_text().replace("inelastic: no completion", "another run's reason")
    real, reads = Path.read_bytes, []

    def swapped_after_first(self):
        data = real(self)
        if self == record:
            reads.append(1)
            if len(reads) == 1:
                record.write_text(other)                  # replaced just after the first read
        return data
    monkeypatch.setattr(Path, "read_bytes", swapped_after_first)
    made, without, why = outcomes.promoted(folder, job)
    assert (made, why) == (0, "") and without == {INELASTIC: "inelastic: no completion"} and len(reads) == 1


def test_a_pointer_removed_between_reads_does_not_lose_its_check(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent)
    record = _record(parent, folder, 1, {})
    record.write_text(record.read_text().replace("model_0", "model_9"))       # changed: the check must refuse it
    real = outcomes._read_json

    def then_gone(path):
        data = real(path)
        if Path(path).name == JOB_OUTPUT:
            Path(path).unlink(missing_ok=True)            # the pointer removed after the page read it
        return data
    monkeypatch.setattr(outcomes, "_read_json", then_gone)
    made, _, why = outcomes.promoted(folder, job)
    assert made is None and "changed since this run wrote it" in why


def test_a_valid_pointer_to_another_run_s_promotion_is_not_read_as_this_one(tmp_path):
    root = tmp_path / "runs"
    parent, other_parent = root / "signal_run", root / "other_signal_run"
    other_parent.mkdir(parents=True)
    folder, job = _job(root, parent)
    other_folder = other_parent / "children" / "promotion_job"
    other_folder.mkdir(parents=True)
    _record(other_parent, other_folder, 1, {})
    (folder / JOB_OUTPUT).write_text((other_folder / JOB_OUTPUT).read_text())   # this job pointing at the other's
    made, _, why = outcomes.promoted(folder, job)
    assert made is None and "not this promotion's" in why
    out = outcomes.promotion_outcome(root, folder, job)
    assert "1 study made" not in out.headline


def test_a_stable_record_is_still_read(tmp_path):
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent)
    _record(parent, folder, 2, {})
    assert outcomes.promoted(folder, job) == (2, {}, "")



def test_a_promoted_study_deleted_since_is_said_to_be_deleted(tmp_path):
    """MF-12 (1.0.2): the page had said "1 study made … each listed under the signal study" after the child was deleted
    through the ordinary study delete. It says what is there now; the count of studies made stays true."""
    import shutil
    root = tmp_path / "runs"
    parent = root / "signal_run"
    folder, job = _job(root, parent)
    _record(parent, folder, 2, {})
    assert outcomes.promotion_outcome(root, folder, job).detail.startswith("2 studies, each listed under the signal")
    shutil.rmtree(parent / "children" / "model_0")
    out = outcomes.promotion_outcome(root, folder, job)
    assert out.headline == "Promotion complete: 2 studies made"
    assert out.detail.startswith("2 studies were made; 1 has since been deleted, 1 is listed under the signal study.")
    shutil.rmtree(parent / "children" / "model_1")
    assert outcomes.promotion_outcome(root, folder, job).detail.startswith(
        "2 studies were made; all have since been deleted.")
