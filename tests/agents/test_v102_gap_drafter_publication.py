"""The agent-workflows audit (2026-11-30): a draft is published as one generation inside its quarantine (AW-03), and
never written through a link at its name (AW-01)."""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from adroit.agents import gap_drafter as gd
from adroit.core.checkpoint import run_lock


def _draft(tag: str, name: str = "controlled gap") -> gd.Draft:
    return gd.Draft(name=name, purpose=f"purpose {tag}", module_code=f"TAG = {tag!r}\n",
                    test_code=f"from controlled_gap import TAG\n\ndef test_tag():\n    assert TAG == {tag!r}\n")


def _packet(folder: Path) -> tuple[str, str, str]:
    """(the module's tag, the tests' tag, the notes' purpose) of a published draft."""
    module = re.search(r"TAG = '(\w)'", (folder / "controlled_gap.py").read_text())[1]
    tests = re.search(r"assert TAG == '(\w)'", (folder / "test_controlled_gap.py").read_text())[1]
    notes = re.search(r"\*\*Purpose\.\*\* purpose (\w)", (folder / "DRAFT.md").read_text())[1]
    return module, tests, notes


def test_a_linked_draft_folder_is_refused_and_its_target_untouched(tmp_path) -> None:
    """AW-01 (high): ``<quarantine>/controlled_gap`` linked to a folder outside it had sent the draft there,
    replacing a file. It is refused, naming the link, and nothing outside changes."""
    root, outside = tmp_path / "quarantine", tmp_path / "elsewhere"
    root.mkdir()
    outside.mkdir()
    (outside / "controlled_gap.py").write_text("ORIGINAL = True\n")
    (root / "controlled_gap").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="is a link or not a folder"):
        gd.write(_draft("A"), "a gap", "model-A", root)
    assert (outside / "controlled_gap.py").read_text() == "ORIGINAL = True\n"
    assert sorted(p.name for p in outside.iterdir()) == ["controlled_gap.py"]


def test_a_linked_file_inside_the_draft_folder_is_set_aside_never_written_through(tmp_path) -> None:
    """AW-01's control: a link at the module's own name moves aside with the previous generation; its target keeps its
    bytes."""
    root, target = tmp_path / "quarantine", tmp_path / "target.py"
    target.write_text("KEEP = 1\n")
    folder = gd.write(_draft("A"), "a gap", "model-A", root)
    (folder / "controlled_gap.py").unlink()
    (folder / "controlled_gap.py").symlink_to(target)
    folder = gd.write(_draft("B"), "a gap", "model-B", root)
    assert target.read_text() == "KEEP = 1\n" and not (folder / "controlled_gap.py").is_symlink()
    assert _packet(folder) == ("B", "B", "B")


def test_a_replacement_is_one_whole_generation_and_the_previous_is_kept(tmp_path) -> None:
    """AW-03 (medium): the module, tests and provenance are one generation (its identity in DRAFT.md); a draft of the
    same name, or of a name with the same slug, replaces it whole, and the one before is kept beside it, renamed."""
    root = tmp_path / "quarantine"
    first = gd.write(_draft("A"), "a gap", "model-A", root)
    generation_a = re.search(r"Generation (\w+)", (first / "DRAFT.md").read_text())[1]
    second = gd.write(_draft("B", name="Controlled-Gap"), "a gap", "model-B", root)       # the same slug
    assert second == first and _packet(second) == ("B", "B", "B")
    assert "model-B" in (second / "DRAFT.md").read_text() and generation_a not in (second / "DRAFT.md").read_text()
    [kept] = [p for p in root.iterdir() if p.name.startswith("controlled_gap.replaced-")]
    assert _packet(kept) == ("A", "A", "A") and generation_a in (kept / "DRAFT.md").read_text()
    assert gd.review(second)[0]


def test_a_second_writer_at_the_same_time_is_refused_not_mixed(tmp_path) -> None:
    """AW-03: two writers had interleaved (module B, tests A, provenance A). One in progress, another is refused, and
    the published draft stays whole."""
    root = tmp_path / "quarantine"
    gd.write(_draft("A"), "a gap", "model-A", root)
    with run_lock(root.resolve()):                     # a writer in progress
        with pytest.raises(RuntimeError, match="Another ADROIT process is already active"):
            gd.write(_draft("B"), "a gap", "model-B", root)
    assert _packet(root / "controlled_gap") == ("A", "A", "A")


@pytest.mark.parametrize("fails_at", ["test_controlled_gap.py", "DRAFT.md", "publication"])
def test_an_interrupted_replacement_leaves_the_previous_draft_whole(tmp_path, monkeypatch, fails_at) -> None:
    """AW-03: interrupted after the module (or the tests, or at publication), a replacement had left module B beside
    tests A and provenance A. The previous generation stays whole, and nothing half-written is left."""
    root = tmp_path / "quarantine"
    gd.write(_draft("A"), "a gap", "model-A", root)
    if fails_at == "publication":
        real = os.rename

        def rename(src, dst, **k):
            if str(src).endswith(".writing"):
                raise OSError("interrupted")
            return real(src, dst, **k)
        monkeypatch.setattr(os, "rename", rename)
    else:
        real = os.open

        def open_(path, flags, *a, **k):
            if str(path) == fails_at:
                raise OSError("interrupted")
            return real(path, flags, *a, **k)
        monkeypatch.setattr(os, "open", open_)
    with pytest.raises(OSError, match="interrupted"):
        gd.write(_draft("B"), "a gap", "model-B", root)
    monkeypatch.undo()
    assert _packet(root / "controlled_gap") == ("A", "A", "A")
    assert sorted(p.name for p in root.iterdir() if not p.name.startswith(".track1")) == ["controlled_gap"]



@pytest.mark.parametrize("swap_before", ["controlled_gap.py", "test_controlled_gap.py", "publication"])
def test_a_staging_folder_replaced_by_a_link_sends_nothing_outside(tmp_path, monkeypatch, swap_before) -> None:
    """The auditor's AWR-01 (high): the staging folder, replaced by a link after it was made, had received all three files
    outside the root, and the link had been published as the draft. The files are now made through the folder's own
    handle, and the name it is published under must be that folder: before the first write, after it, or between the
    check and the publication, the swap sends nothing outside, the draft is refused, and the previous one stays."""
    root, outside = tmp_path / "quarantine", tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "controlled_gap.py").write_text("ORIGINAL = True\n")
    gd.write(_draft("A"), "a gap", "model-A", root)
    staging = {}

    def swap() -> None:
        staging["name"] = True                            # once (its own renames go through the patched rename)
        [name] = [p.name for p in root.iterdir() if p.name.endswith(".writing")]
        (root / name).rename(root / (name + ".moved"))
        (root / name).symlink_to(outside, target_is_directory=True)
    if swap_before == "publication":
        real_rename = os.rename

        def rename(src, dst, **k):
            if str(src).endswith(".writing") and "name" not in staging:
                swap()
            return real_rename(src, dst, **k)
        monkeypatch.setattr(os, "rename", rename)
    else:
        real_open = os.open

        def open_(path, flags, *a, **k):
            if str(path) == swap_before and "name" not in staging:
                swap()
            return real_open(path, flags, *a, **k)
        monkeypatch.setattr(os, "open", open_)
    with pytest.raises(ValueError, match="replaced"):
        gd.write(_draft("B"), "a gap", "model-B", root)
    monkeypatch.undo()
    assert sorted(p.name for p in outside.iterdir()) == ["controlled_gap.py"]
    assert (outside / "controlled_gap.py").read_text() == "ORIGINAL = True\n"
    assert not (root / "controlled_gap").is_symlink() and _packet(root / "controlled_gap") == ("A", "A", "A")
