"""UO-05 (1.0.2): the negative-control runner counts a control caught only for pytest's exit 1 with a named failed test;
a start-up failure, a collection error, no test run or a failed launch is an error, never a catch."""
from __future__ import annotations

import runpy
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
runner = runpy.run_path(str(ROOT / "docs" / "usable_models" / "negative_controls.py"), run_name="controls_import")


@pytest.mark.parametrize("code, output, kind", [
    (1, "FAILED tests/x.py::test_a - AssertionError\n1 failed", "caught"),
    (1, "1 error during collection", "error"),
    (0, "3 passed", "passed"),
    (2, "ERROR: usage", "error"), (4, "ERROR: file or directory not found", "error"),
    (5, "no tests ran", "error"), (None, "OSError: launch failed", "error")])
def test_only_a_named_failure_is_a_catch(code, output, kind) -> None:
    assert runner["outcome"](code, output)[0] == kind


def test_a_real_start_up_failure_is_not_a_catch(tmp_path) -> None:
    """pytest given a path that does not exist exits 4 with no test run: an error."""
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rf", "-p", "no:cacheprovider",
                          str(tmp_path / "missing_test.py")], capture_output=True, text=True)
    assert run.returncode == 4 and runner["outcome"](run.returncode, run.stdout + run.stderr)[0] == "error"
