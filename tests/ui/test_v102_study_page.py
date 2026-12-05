"""OB-01 (1.0.2): a study's page reads its version off the server's own thread, so other pages are answered
meanwhile, and builds a large study's points and report details only when they are opened. Offline."""
from __future__ import annotations

import threading
from pathlib import Path
from urllib.parse import urlencode

from nicegui import ui
from nicegui.testing import User

from adroit.ui import pages
from adroit.ui.app import build_pages
from tests.orchestrator.test_annotations import _study


async def test_the_study_s_version_is_read_off_the_server_thread(user: User, tmp_path, monkeypatch) -> None:
    from adroit.evidence import version
    root = tmp_path / "runs"
    folder = Path(_study(root, "a study").folder)
    build_pages(root)
    threads = []
    real = version.resolve

    def recorded(*a, **k):
        threads.append(threading.current_thread() is threading.main_thread())
        return real(*a, **k)
    monkeypatch.setattr(version, "resolve", recorded)
    await user.open("/study?" + urlencode({"path": folder.name}))
    await user.should_see(marker="saved_in_studies")
    assert threads == [False]                   # read in a worker, the server's loop free meanwhile


async def test_a_long_part_is_built_when_opened_and_a_short_one_at_once(user: User) -> None:
    built = []

    @ui.page("/lazy")
    def lazy_page() -> None:
        pages.lazy_expansion("long", lambda: built.append("long") or ui.label("the long part"), "long")
        pages.lazy_expansion("short", lambda: built.append("short") or ui.label("the short part"), "short", eager=True)
    await user.open("/lazy")
    await user.should_see("the short part")
    assert built == ["short"]
    box = next(iter(user.find(marker="long").elements))
    box.value = True                            # opened
    await user.should_see("the long part")
    assert built == ["short", "long"]
    box.value = False
    box.value = True                            # opened again: built once
    assert built == ["short", "long"]
