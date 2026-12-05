"""OB-07 (1.0.2): a study's record lists its outputs, never a publication's own markers."""
from __future__ import annotations


def test_a_publication_s_markers_are_never_listed_among_a_study_s_outputs(tmp_path) -> None:
    """OB-07 (1.0.2): a completed study's record had named PUBLICATION_INCOMPLETE.txt among its outputs, which its
    folder no longer held."""
    from adroit.evidence.build import MARK
    from adroit.orchestrator import studies
    folder = tmp_path / "study"
    folder.mkdir()
    (folder / "result.json").write_text("{}")
    (folder / MARK).write_text("publishing")
    (folder / f"promotion_x.json.{MARK}").write_text("publishing")
    study = studies.record(folder, "track1", "a study")
    assert study.outputs == ["result.json"]
