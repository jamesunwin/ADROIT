"""The external-drivers audit (2026-11-30): the Haxton responses' cache bound to the inputs it was computed from
(ED-02), responses refused unless whole (ED-03), and a computation bounded in time (ED-05). The real driver runs in a
real subprocess against a stand-in for the Mu2e script's interface and a one-number density matrix; nothing of the
person's tools folder is read or written."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from adroit.core.config import get_settings
from adroit.core.dm_state import Isotope
from adroit.physics import haxton

MU2E = '''# A stand-in for the Mu2e script's interface: its density matrix is one number, the scale
import json, math, time
from pathlib import Path
from types import SimpleNamespace
MODE = json.loads(Path(__file__).with_name("mode.json").read_text())["mode"]
def readint(data):
    if MODE == "hang":
        while True:
            time.sleep(1)
    a = data["Isotope"]; symbol = elements["target"]["symbol"]
    data["scale"] = float((elasticDir / f"{symbol}{a}_{data['Interaction']}.txt").read_text())
    isospins = [] if MODE == "empty" else [0.0] if MODE == "isoscalar_only" else [1.0] if MODE == "isovector_only" \
        else [0.0, 1.0]
    data["isotopeme"] = {a: [SimpleNamespace(J0=0.0, T0=t) for t in isospins]}
def value(data, a, me, y, k):
    if MODE == "nan":
        return float("nan")
    if MODE == "zero_spin" and k != 1.0:
        return 0.0
    return data["scale"] * k * (2.0 if me.T0 == 0 else -0.5) * math.exp(-y)
def FM(d, a, m, y): return value(d, a, m, y, 1.0)
def FSigmaP(d, a, m, y): return value(d, a, m, y, 2.0)
def FSigmaPP(d, a, m, y): return value(d, a, m, y, 3.0)
def FDelta(d, a, m, y): return value(d, a, m, y, 4.0)
def FPhiPP(d, a, m, y): return value(d, a, m, y, 5.0)
def FPhiTP(d, a, m, y): return value(d, a, m, y, 6.0)
def main(): raise RuntimeError("the script's main must not run")
main()
'''
F19 = Isotope(element="F", mass_number=19, atomic_number=9, spin=0.5, mass_fraction=1.0)


def _forget() -> None:
    """Every in-memory response cache emptied, whatever it is called."""
    for name in ("_splines_of", "_splines"):
        getattr(getattr(haxton, name, None), "cache_clear", lambda: None)()


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """A private tools folder, Elastic folder and Mu2e script; ``set(mode=…, scale=…)`` changes them."""
    elastic, script = tmp_path / "elastic", tmp_path / "mu2e" / "python" / "mu2e.py"
    elastic.mkdir()
    script.parent.mkdir(parents=True)
    script.write_text(MU2E)
    monkeypatch.setattr(get_settings(), "tools_dir", tmp_path / "tools")
    monkeypatch.setattr(haxton, "_paths", lambda: (elastic, script, Path(sys.executable)))
    _forget()
    runs = []
    real = subprocess.run
    monkeypatch.setattr(haxton.subprocess, "run", lambda *a, **k: runs.append(a) or real(*a, **k))

    def set(mode: str = "good", scale: float | None = None) -> None:
        (script.parent / "mode.json").write_text(json.dumps({"mode": mode}))
        if scale is not None:
            density = elastic / "F19_usdb.txt"
            before = density.stat().st_mtime_ns if density.exists() else 0
            density.write_text(f"{scale:.1f}")
            os.utime(density, ns=(before + 2_000_000_000, before + 2_000_000_000))   # a later write, surely
    set(scale=1.0)
    (elastic / "C12_ck.txt").write_text("1.0")                 # an N = Z nucleus too (OI-03)
    (elastic / "Xe132_GCN5082.txt").write_text("1.0")          # and a heavy N ≠ Z one
    yield set, runs, tmp_path
    _forget()


def _coherent(isotope=F19) -> float:
    return float(haxton.form_factors(isotope)["M|0|0"][0])


def test_a_changed_density_matrix_is_computed_again_on_disk_and_in_memory(tools) -> None:
    """ED-02 (high): a changed input had left the old responses in use, on disk and in a long-lived process. Unchanged,
    the cache is reused; changed, both the file and the splines follow the new input (its responses four times the
    old, the matrix elements doubled)."""
    set_, runs, _ = tools
    q = np.array([0.01, 0.05])
    before = haxton.responses(F19, q, 1.7)
    assert _coherent() == pytest.approx(2.0) and len(runs) == 1
    assert _coherent() == pytest.approx(2.0) and len(runs) == 1                     # unchanged: reused
    set_(scale=2.0)
    assert _coherent() == pytest.approx(4.0) and len(runs) == 2                     # changed: computed again
    after = haxton.responses(F19, q, 1.7)
    assert after[0] == pytest.approx(4.0 * before[0])                               # and in memory


def test_a_changed_script_or_driver_or_an_old_layout_is_computed_again(tools, monkeypatch, tmp_path) -> None:
    """ED-02: the identity includes the Mu2e scripts and the driver, and a cache without it (the layout before) is
    computed again, never trusted."""
    set_, runs, root = tools
    _coherent()
    script = root / "mu2e" / "python" / "mu2e.py"
    script.write_text("# a revision\n" + script.read_text())          # (it must still end with main())
    _coherent()
    driver = tmp_path / "haxton_driver.py"
    driver.write_text(haxton.DRIVER.read_text())
    monkeypatch.setattr(haxton, "DRIVER", driver)
    _coherent()
    assert len(runs) == 2                                  # a copy of the same driver is the same driver
    driver.write_text(haxton.DRIVER.read_text() + "\n# a revision\n")
    _coherent()
    assert len(runs) == 3
    cache = haxton._cache(F19, "usdb")
    cache.write_text(json.dumps(json.loads(cache.read_text()).get("responses", {"M|0|0": [9.0] * 121})))  # no identity
    assert _coherent() == pytest.approx(2.0) and len(runs) == 4


@pytest.mark.parametrize("mode, words", [("empty", "are empty: missing, not zero"),
                                         ("nan", "is not 121 finite values"),
                                         ("isovector_only", "lack the coherent response M|0|0")])
def test_responses_that_are_not_whole_are_refused_and_never_cached(tools, mode, words) -> None:
    """ED-03 (high): an empty set of responses had become zero scattering. Missing, not finite, or without the coherent
    response for both isospins, they are refused by name, and nothing is cached."""
    set_, _, _ = tools
    set_(mode)
    with pytest.raises(haxton.ResponsesUnavailable, match=words.replace("|", r"\|")):
        haxton.form_factors(F19)
    assert not haxton._cache(F19, "usdb").exists()


@pytest.mark.parametrize("stored", [{}, {"M|0|0": [1.0, 2.0]}, {"M|0|0": [float("nan")] * 121}])
def test_a_cache_that_is_not_whole_is_computed_again_not_read_as_zero(tools, stored) -> None:
    """ED-03: a syntactically valid cache of the right inputs that is empty, of the wrong length or not finite is
    computed again (its whole responses then used), never read as zero."""
    set_, runs, _ = tools
    cache = haxton._cache(F19, "usdb")
    identity = haxton.input_identity(F19) if hasattr(haxton, "input_identity") else ""
    cache.write_text(json.dumps({"identity": identity, "responses": stored} if identity else stored))
    assert _coherent() == pytest.approx(2.0) and len(runs) == 1


C12 = Isotope(element="C", mass_number=12, atomic_number=6, spin=0.0, mass_fraction=1.0)
XE132 = Isotope(element="Xe", mass_number=132, atomic_number=54, spin=0.0, mass_fraction=1.0)


def test_a_nucleus_of_equal_protons_and_neutrons_needs_no_isovector_response(tools) -> None:
    """ED-03's check had required the isovector coherent response for every nucleus, and refused C12 and Si28
    (isospin 0), whose density matrices give none. For N = Z only the isoscalar one is required."""
    set_, _, _ = tools
    set_("isoscalar_only")
    f = haxton.form_factors(C12)
    assert "M|0|0" in f and "M|0|1" not in f


@pytest.mark.parametrize("isotope", [F19, XE132], ids=["F19", "Xe132"])
def test_a_nucleus_with_more_neutrons_needs_its_isovector_response(tools, isotope) -> None:
    """The auditor's OI-03 (high): the correction had waived the isovector coherent response for every nucleus, so a missing
    one read as zero isovector scattering for F19 and Xe132, whose isovector charge is proportional to Z − N. Wherever
    N ≠ Z it is required, and nothing is cached without it."""
    set_, _, _ = tools
    set_("isoscalar_only")
    with pytest.raises(haxton.ResponsesUnavailable, match=r"lack the coherent response M\|0\|1"):
        haxton.form_factors(isotope)
    assert not haxton._cache(isotope, haxton.INTERACTIONS[isotope.element]).exists()


def test_a_component_that_is_present_and_zero_is_kept(tools) -> None:
    """ED-03's control: a response present and zero (here every spin response) is a zero, kept; the rate path runs."""
    set_, _, _ = tools
    set_("zero_spin")
    f = haxton.form_factors(F19)
    assert np.all(f["SigmaP|0|0"] == 0.0) and _coherent() == pytest.approx(2.0)
    assert haxton.responses(F19, np.array([0.01]), 1.7)[0, 0, 0, 0] > 0


def test_a_computation_that_does_not_finish_is_refused_in_time_and_caches_nothing(tools, monkeypatch) -> None:
    """ED-05 (medium): the computation had no deadline, and a stalled backend left its caller waiting. It is refused
    after ``TIMEOUT_S`` (``ADROIT_HAXTON_TIMEOUT_S``), naming it, and nothing is cached."""
    set_, _, _ = tools
    set_("hang")
    monkeypatch.setattr(haxton, "TIMEOUT_S", 1.0)
    with pytest.raises(haxton.ResponsesUnavailable, match="did not finish within 1 s"):
        haxton.form_factors(F19)
    assert not haxton._cache(F19, "usdb").exists()
