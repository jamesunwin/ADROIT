"""The auditor's recheck of the OIR repairs and four deferred-list items (``audit/v102_oir_small4_audit.md``, 2026-12-02):
OS-03, OS-05, OS-07 (a large result's headline), OS-04 and OS-08 (the favourite star), OS-09 (a long study name).
OS-01 is in ``tests/parameter_space/test_v102_relic_branches.py``, OS-02 and OS-06 in ``test_v102_oir_repairs.py``."""
from __future__ import annotations

import copy
import json
import threading

import pytest

from adroit.orchestrator import study_headline


def _stale(claim: dict) -> None:
    """A claim bound to a record whose fingerprint is not the record's now: its certification reads stale."""
    bound = claim["certificate"]["bound"]
    bound["records"] = {**bound.get("records", {}), "no-such-record": "0" * 64}


# --- OS-05 (medium): the reduced copy keeps what the headline's certification rests on -------------------------------

@pytest.mark.eos_band
@pytest.mark.needs("eos")
def test_a_reduced_result_reads_the_same_headline_as_the_whole(tmp_path) -> None:
    """The auditor's cases: an exclusion resting only on a table point certified before (full: STALE CERTIFICATION; the
    reduced copy, without ``rests_on`` and ``rests_on_tables``, had read it certified), and an unused stale point the
    reduced copy had counted. Every variant reads the same from the whole result and its reduced copy."""
    from tests.orchestrator.test_cs_recheck import _excluded
    data = _excluded(tmp_path / "study").model_dump(mode="json")
    assert data["rests_on_tables"] == {"lower": [2]}
    table_stale = copy.deepcopy(data)
    _stale(table_stale["eos_thermal"]["lower"][2])
    unused_stale = copy.deepcopy(data)
    unused_stale["rests_on"] = []
    _stale(unused_stale["thermal"][0])
    empty = copy.deepcopy(data)
    empty["rests_on"], empty["rests_on_tables"] = [], {}
    assert "STALE CERTIFICATION" in study_headline.headline(table_stale, "single_idea").words
    assert "STALE" not in study_headline.headline(unused_stale, "single_idea").words
    for d in (data, table_stale, unused_stale, empty):
        reduced = study_headline.reduced(d)
        assert {"rests_on", "rests_on_tables"} <= set(reduced)
        assert study_headline.headline(reduced, "single_idea") == study_headline.headline(d, "single_idea")


# --- OS-03 (high): a large result's record is bound to the result read ----------------------------------------------

def _large(tmp_path, monkeypatch):
    from adroit.core.config import get_settings
    from tests.orchestrator.test_vi_audit import publish, versions
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path / "data")
    folder = tmp_path / "study"
    a, b = versions(folder)
    publish(folder, a, "A")
    return folder, b


def test_a_large_result_replaced_beside_its_record_is_not_listed_under_its_title(tmp_path, monkeypatch) -> None:
    """The auditor's case: A published, then only its result replaced by B. The whole read had said the record describes
    another result; the large read had said "unread" and listed B's headline under A's title."""
    from adroit.core.durable import write_atomic
    from adroit.evidence.version import resolve
    folder, b = _large(tmp_path, monkeypatch)
    write_atomic(folder / "result.json", b.model_dump_json().encode())
    whole, large = resolve(folder, evidence=False), resolve(folder, evidence=False, limit=10)
    assert whole.record_state == large.record_state == "other"
    assert study_headline.listed(large) == study_headline.listed(whole) and "A study" not in study_headline.listed(large)
    assert large.headline() == whole.headline()


def test_a_large_result_changed_while_read_is_not_bound(tmp_path, monkeypatch) -> None:
    """Replaced between the list's read and the hash: not read as the listed version, and its record not bound."""
    import os

    from adroit.evidence.version import resolve
    folder, _ = _large(tmp_path, monkeypatch)
    large = resolve(folder, evidence=False, limit=10)
    content = (folder / "result.json").read_bytes()
    (folder / "result.json").write_bytes(content + b" ")
    os.utime(folder / "result.json", ns=(1, 1))
    assert large.record_state == "unread" and "changed while it was read" in large.headline().damage
    assert not large.headline().words                     # no headline of another version under the record's title


# --- OS-07 (medium): an incomplete cached copy is a miss -------------------------------------------------------------

@pytest.mark.parametrize("kept", [{}, {"damage": None}, {"damage": "", "data": None}, {"damage": "", "data": [1]},
                                  {"damage": 3, "data": {}}, {"damage": "x", "data": {"level": "viable"}},
                                  {"schema": 1}], ids=["digest_only", "damage_null", "no_data", "data_a_list",
                                                       "damage_a_number", "damaged_with_data", "earlier_form"])
def test_an_incomplete_cached_copy_is_read_again(tmp_path, monkeypatch, kept) -> None:
    """The auditor's case: valid JSON holding only the digest had raised KeyError('damage')."""
    from adroit.evidence.version import resolve
    folder, _ = _large(tmp_path, monkeypatch)
    expected = resolve(folder, evidence=False).headline()
    assert resolve(folder, evidence=False, limit=10).headline() == expected
    [cache] = (tmp_path / "data" / "cache" / "study-headlines").iterdir()
    stored = json.loads(cache.read_text())
    cache.write_text(json.dumps({"schema": stored["schema"], "sha256": stored["sha256"], **kept}))
    assert resolve(folder, evidence=False, limit=10).headline() == expected
    assert json.loads(cache.read_text()) == stored                       # read again, and kept whole


# --- OS-04 (high): the favourite is written into the annotation as it is then ---------------------------------------

def test_a_favourite_marked_while_a_note_is_saved_keeps_the_note(tmp_path, monkeypatch) -> None:
    """The auditor's case: the star had read the annotation, a label and note were saved, and the star then wrote back the
    annotation it had read. The star's read is now under the lock its write holds, so the note saved first is kept,
    and one saved after the star keeps the favourite."""
    from adroit.orchestrator import annotations as an
    root, folder = tmp_path, tmp_path / "study"
    folder.mkdir()
    an.save(root, folder, an.Annotation(label="before", note="original"))
    real = an._raw
    paused, resume = threading.Event(), threading.Event()

    def slow(r):
        found = real(r)
        if threading.current_thread().name == "star":
            paused.set()
            resume.wait(5)
        return found
    monkeypatch.setattr(an, "_raw", slow)
    star = threading.Thread(target=an.set_favourite, args=(root, folder, True), name="star")
    star.start()
    assert paused.wait(5)
    saver = threading.Thread(target=an.save, args=(root, folder, an.Annotation(label="after", note="changed")))
    saver.start()
    saver.join(0.5)
    assert saver.is_alive()                                    # the note's save waits for the star's lock
    resume.set()
    star.join(5)
    saver.join(5)
    final = an.load(root)[an.key(root, folder)]
    assert (final.label, final.note) == ("after", "changed")   # the later save, whole
    an.save(root, folder, an.Annotation(label="before", note="original"))
    an.set_favourite(root, folder, True)
    final = an.load(root)[an.key(root, folder)]
    assert final.favourite and (final.label, final.note) == ("before", "original")


# --- OS-09 (medium): a long study name ------------------------------------------------------------------------------

LONG = "A very long study name " * 14                        # 322 characters


@pytest.mark.parametrize("kind", ["track1", "signal", "single_idea"])
def test_a_long_name_s_default_folder_is_one_path_component(tmp_path, monkeypatch, kind) -> None:
    """The auditor's case: a 300-character --name had failed (File name too long). Its default folder's stem is cut to one
    component's length; a given folder is used as it is."""
    from adroit.core.config import get_settings
    from adroit.orchestrator import runs
    monkeypatch.setattr(get_settings(), "runs_dir", tmp_path / "runs")
    made = runs._folder(None, f"{kind}_{runs.slug(LONG)}")
    assert made.is_dir() and len(made.name) <= runs.MAX_STEM and made.name.startswith(f"{kind}_A_very_long")
    assert runs._folder(tmp_path / "given", f"{kind}_{runs.slug(LONG)}") == tmp_path / "given"
    short = runs._folder(None, f"{kind}_short")
    assert short.name == f"{kind}_short"                     # a stem within the limit is unchanged


def test_a_long_named_study_keeps_its_whole_title(tmp_path, monkeypatch) -> None:
    """Its folder by its cut stem (``runs._folder``), its record by the production writer (``runs._write``), the title
    whole (the scan itself is not needed for its name: the auditor's control replaced it by a fixed result)."""
    from adroit.core.config import get_settings
    from adroit.orchestrator import runs
    from tests.orchestrator.test_vi_audit import versions
    fixed, _ = versions(tmp_path / "fixture")
    monkeypatch.setattr(get_settings(), "runs_dir", tmp_path / "runs")
    out = runs._folder(None, f"track1_{runs.slug(LONG)}")
    runs._write(out, fixed, "# report\n", "track1", LONG, {"fixture_model": "long"})
    assert json.loads((out / "study.json").read_text())["title"] == LONG and len(out.name) <= runs.MAX_STEM
