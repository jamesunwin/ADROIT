"""OT-07 (1.0.2): a project under a symlinked folder (on macOS /var and /tmp are symlinks): the experimental library
works there, and a promotion's report compares its folders; a symlink inside the library is still refused."""
from __future__ import annotations

import pytest

from adroit.library.experimental import ExperimentalCatalog
from adroit.orchestrator.promote import _under


def test_the_library_under_a_symlinked_parent_works_and_a_link_inside_it_is_refused(tmp_path) -> None:
    real = tmp_path / "real"
    (real / "library" / "uploads").mkdir(parents=True)
    linked = tmp_path / "linked"
    linked.symlink_to(real)
    catalog = ExperimentalCatalog(linked / "library")
    assert catalog.path("uploads/x.json") == linked / "library" / "uploads" / "x.json"
    (real / "elsewhere").mkdir()
    (real / "library" / "inner").symlink_to(real / "elsewhere")
    with pytest.raises(ValueError, match="must not be symlinks"):
        catalog.path("inner/x.json")


def test_a_promotion_s_folders_compare_under_a_symlinked_parent(tmp_path) -> None:
    real = tmp_path / "real"
    (real / "run" / "children" / "c0").mkdir(parents=True)
    linked = tmp_path / "linked"
    linked.symlink_to(real)
    parent = str((linked / "run").resolve())                  # stored resolved
    assert str(_under(str(linked / "run" / "children" / "c0"), parent)) == "children/c0"
