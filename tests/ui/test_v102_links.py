"""OB-06 (1.0.2): every link to a study or a run's live view encodes its folder (a name with & or # had cut the link
short). An inventory of the pages' sources, and the study page's parent and child links read through."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BARE = re.compile(r"""/(live|study)\?path=(?:\{|['"]\s*\+(?!\s*quote\())""")


def test_no_page_builds_a_study_or_live_link_from_a_bare_folder_name() -> None:
    found = [f"{f.relative_to(ROOT)}:{n}" for f in sorted((ROOT / "adroit" / "ui").glob("*.py"))
             for n, line in enumerate(f.read_text().splitlines(), 1) if BARE.search(line)]
    assert found == []


def test_the_pattern_sees_a_bare_link() -> None:
    assert BARE.search('ui.link(x, f"/study?path={rel(root, child)}")')
    assert BARE.search("submission.go('/live?path='+rel(root,job.folder))")
    assert not BARE.search('"/live?path=" + quote(rel(root, job.folder), safe="/")')
