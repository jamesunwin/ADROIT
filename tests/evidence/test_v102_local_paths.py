"""AL4-16 (1.0.2): the export's count of the machine's paths reads a report's Markdown too, and is not stopped by a
segment longer than a name may be; the credential check sees a key folded across lines inside a JSON string with its
indentation, raw or escaped. Offline."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adroit.evidence.archive import credential_like, local_paths

KEY = "sk-ant-" + "A1b2C3d4" * 4


def test_a_report_s_paths_are_counted_with_the_home_folder_itself() -> None:
    home = str(Path.home())
    note = local_paths({"report.md": f"written to `{home}/runs/x` (see {home}).".encode()})
    assert note.startswith("this bundle carries 2 absolute paths") and "2 of them under its home directory" in note


def test_an_overlong_first_segment_is_not_a_path_and_does_not_stop_the_count() -> None:
    home = str(Path.home())
    files = {"a.json": json.dumps(["/" + "a" * 300 + "/b/c", f"{home}/x/y"]).encode()}
    assert local_paths(files).startswith("this bundle carries 1 absolute paths")


@pytest.mark.parametrize("fold", ["\n    ", "\r\n\t", "\n", "\r\n  "])
def test_a_key_folded_inside_a_json_string_is_seen(fold) -> None:
    assert credential_like(json.dumps({"log": KEY[:12] + fold + KEY[12:]}).encode())
    assert credential_like((KEY[:12] + fold + KEY[12:]).encode())


def test_ordinary_text_with_line_breaks_holds_no_key() -> None:
    assert not credential_like(json.dumps({"note": "a risk-\n    assessment of everything"}).encode())
