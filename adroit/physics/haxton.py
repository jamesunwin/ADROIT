"""Nuclear responses from the updated density matrices of Haxton and McElvain (DM5).

LZ computes its signal spectra with one-body density matrices for xenon that
were revised after the published shell-model tables (arXiv:2312.02030,
section II; github.com/Berkeley-Electroweak-Physics/Elastic). They change the
spin-dependent responses in particular. This module turns those density
matrices into the eight response functions W_k^{ττ'}(y) with the multipole
matrix elements of the Mu2e scripts of the same group (BSD-3), run in their
own environment (``haxton_driver.py``). Neither the density matrices nor the
scripts are copied into this repository: both are fetched into the tools
folder, and the tabulated form factors are cached there.

**Normalisation.** The driver returns the reduced matrix elements
F_k(J; τ) = ⟨J_i‖Σ_i O_J(i) t^τ(i)‖J_i⟩, with t^0 = 1 and t^1 = τ₃ (+1 for a
proton); at y = 0, F_M(0; 0) = A √(2J_i+1)/√(4π). The responses in the
normalisation of ``nuclear`` (τ = 0 multiplying c^p + c^n) are

    W_k^{ττ'}(y) = ¼ Σ_J F_k(J; τ) F_k(J; τ'),

and for the two interferences W_{Φ''M} = ¼ Σ_J F_Φ''(J; τ) F_M(J; τ') and
W_{ΔΣ'} = ¼ Σ_J F_Δ(J; τ) F_Σ'(J; τ'). The tests check these against the
published tables where the density matrices coincide.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline

from adroit.core.config import get_settings
from adroit.core.dm_state import Isotope
from adroit.external import fetch
from adroit.physics.conventions import HBARC_GEV_FM

ELASTIC = "Elastic density matrices (Haxton & McElvain)"
MU2E = "Mu2e nuclear-response scripts (Berkeley-Electroweak-Physics)"
DRIVER = Path(__file__).with_name("haxton_driver.py")
Y_GRID = np.linspace(0.0, 6.0, 121)
# The shell-model interaction of each isotope's density matrix: LZ's GCN5082 for xenon.
INTERACTIONS = {"Xe": "GCN5082", "I": "GCN5082", "Cs": "GCN5082", "Ge": "GCN2850", "F": "usdb",
                "Na": "usdb", "Al": "usdb", "Si": "usdb", "C": "ck", "Ar": "Sussex"}
PAIRS = {  # response index in nuclear.RESPONSES → (left operator, right operator)
    0: ("M", "M"), 1: ("SigmaPP", "SigmaPP"), 2: ("SigmaP", "SigmaP"), 3: ("PhiPP", "PhiPP"),
    4: ("PhiTP", "PhiTP"), 5: ("Delta", "Delta"), 6: ("PhiPP", "M"), 7: ("Delta", "SigmaP")}


class ResponsesUnavailable(RuntimeError):
    """The density matrices or the scripts have not been fetched, or an isotope is not covered."""


def _paths() -> tuple[Path, Path, Path]:
    """(the Elastic folder, the Mu2e script, the Mu2e environment's Python)."""
    elastic, mu2e = fetch.locate(ELASTIC), fetch.locate(MU2E)
    if elastic is None or mu2e is None:
        raise ResponsesUnavailable(f"fetch {ELASTIC!r} and {MU2E!r} first")
    python = get_settings().tools_dir / ".venv-mu2e" / "bin" / "python"
    if not python.exists():
        raise ResponsesUnavailable(f"build the Mu2e environment at {python.parent.parent}")
    return elastic, mu2e / "python" / "mu2e.py", python


# the isotopes for which the release publishes a revised density matrix (Haxton & McElvain's Elastic folder); another
# isotope takes the shell model under haxton_2022, by design and recorded (F1-01)
PUBLISHED: dict[str, tuple[int, ...]] = {
    "Xe": (128, 129, 130, 131, 132, 134, 136), "I": (127,), "Cs": (133,), "Ge": (70, 72, 73, 74, 76),
    "F": (19,), "Na": (23,), "Al": (27,), "Si": (28, 29, 30), "C": (12, 13), "Ar": (40,)}


def published(isotope: Isotope) -> bool:
    """Whether the release publishes a revised density matrix for ``isotope``."""
    return isotope.mass_number in PUBLISHED.get(isotope.element, ())


def density_matrix_file(isotope: Isotope) -> Path | None:
    """The isotope's density-matrix file in the Elastic folder, if there is one."""
    try:
        elastic = _paths()[0]
    except ResponsesUnavailable:
        return None
    interaction = INTERACTIONS.get(isotope.element)
    if interaction is None:
        return None
    for name in (interaction, interaction.lower(), interaction.upper()):
        path = elastic / f"{isotope.element}{isotope.mass_number}_{name}.txt"
        if path.is_file():
            return path
    return None


def _cache(isotope: Isotope, interaction: str) -> Path:
    folder = get_settings().tools_dir / "nuclear-responses"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"haxton_{isotope.name}_{interaction}.json"


# --- what a cached response is of, and what it must hold (the external-drivers audit, 2026-11-30) ----------------------
FORMAT = 2               # the cache's layout: {"identity": …, "responses": {…}}; a file of another layout is computed again
TIMEOUT_S = float(os.environ.get("ADROIT_HAXTON_TIMEOUT_S", "1800"))     # one isotope's responses (ED-05)


def _density_file(elastic: Path, isotope: Isotope, interaction: str) -> Path | None:
    for name in (interaction, interaction.lower(), interaction.upper()):
        path = elastic / f"{isotope.element}{isotope.mass_number}_{name}.txt"
        if path.is_file():
            return path
    return None


def _signature(paths: tuple[Path, ...]) -> tuple:
    """Each input file's path, size and modification time: what a change of its bytes changes."""
    out = []
    for path in paths:
        try:
            stat = path.stat()
            out.append((str(path), stat.st_size, stat.st_mtime_ns))
        except OSError:
            out.append((str(path), -1, -1))
    return tuple(out)


@lru_cache(maxsize=256)
def _digest(signature: tuple) -> str:
    """The inputs' identity for their ``_signature``: their bytes, with the grid and the cache's layout."""
    h = hashlib.sha256(json.dumps({"format": FORMAT, "y": Y_GRID.tolist()}).encode())
    for name, size, _ in signature:
        h.update(name.rsplit("/", 1)[-1].encode() + b"\0")
        h.update(Path(name).read_bytes() if size >= 0 else b"<missing>")
        h.update(b"\0")
    return h.hexdigest()


def input_identity(isotope: Isotope, interaction: str | None = None) -> str:
    """What an isotope's responses are computed from (ED-02: the cache had been kept by its existence alone, and a
    changed density matrix, script or driver left the old responses in use, on disk and in memory): the density
    matrix's bytes, the Mu2e scripts' and data's, the driver's, the grid and the layout. Read by size and modification
    time first, so that unchanged inputs are not read again."""
    interaction = interaction or INTERACTIONS[isotope.element]
    elastic, script, _ = _paths()
    density = _density_file(elastic, isotope, interaction)
    if density is None:
        raise ResponsesUnavailable(f"no {interaction} density matrix for {isotope.name} in {elastic}")
    folder = script.parent
    scripts = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix in (".py", ".yaml", ".yml"))
    return _digest(_signature((density, DRIVER, *scripts)))


OPERATORS = {left for pair in PAIRS.values() for left in pair}      # the operators a response may name


def checked(responses: dict, isotope: Isotope) -> dict[str, np.ndarray]:
    """The responses as arrays, refused unless whole (ED-03: an empty set had become zero scattering): at least one
    response, each keyed "operator|J|τ" with a known operator, isospin 0 or 1, and a finite array on ``Y_GRID``, and
    the coherent response's isoscalar part (M, J = 0, τ = 0), which every nucleus has, and its isovector part (τ = 1),
    proportional to Z − N at zero momentum, wherever N ≠ Z; only a nucleus of equal protons and neutrons (C12, Si28: an
    isospin-0 ground state) may lack it (the auditor's OI-03: it had been waived for every nucleus, and a missing isovector
    response read as zero for F19 and Xe132). A component that is present and zero is kept: only what is missing or
    not a number is refused."""
    if not isinstance(responses, dict) or not responses:
        raise ResponsesUnavailable(f"the nuclear responses of {isotope.name} are empty: missing, not zero")
    out = {}
    for key, values in responses.items():
        parts = str(key).split("|")
        if len(parts) != 3 or parts[0] not in OPERATORS or parts[2] not in ("0", "1") or not parts[1].isdigit():
            raise ResponsesUnavailable(f"the nuclear responses of {isotope.name} name an unknown response {key!r}")
        array = np.asarray(values, dtype=float)
        if array.shape != Y_GRID.shape or not np.all(np.isfinite(array)):
            raise ResponsesUnavailable(f"the nuclear response {key} of {isotope.name} is not {Y_GRID.size} finite "
                                       "values")
        out[key] = array
    neutrons = isotope.mass_number - isotope.atomic_number
    required = ["M|0|0"] + (["M|0|1"] if neutrons != isotope.atomic_number else [])
    missing = [k for k in required if k not in out]
    if missing:
        raise ResponsesUnavailable(f"the nuclear responses of {isotope.name} lack the coherent response "
                                   f"{', '.join(missing)}")
    return out



def _stored(cache: Path, identity: str, isotope: Isotope) -> dict[str, np.ndarray] | None:
    """The cached responses, where they are of these inputs and whole; None where there are none, or they are of
    other inputs, another layout or not whole (then computed again)."""
    try:
        data = json.loads(cache.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("identity") != identity:
        return None
    try:
        return checked(data.get("responses"), isotope)
    except ResponsesUnavailable:
        return None


def form_factors(isotope: Isotope, interaction: str | None = None) -> dict[str, np.ndarray]:
    """F_k(J; τ) on ``Y_GRID``, keyed "operator|J|τ", computed once and cached with the identity of the inputs it was
    computed from (``input_identity``): a cache of other inputs is computed again (ED-02), what is computed or read is
    refused unless whole (``checked``, ED-03), and a computation that does not finish within ``TIMEOUT_S`` is refused,
    nothing cached (ED-05).

    Args:
        isotope: the nucleus.
        interaction: the shell-model interaction of the density matrix
            ("GCN5082", "bw", ...); by default ``INTERACTIONS[element]``.
    """
    interaction = interaction or INTERACTIONS[isotope.element]
    cache = _cache(isotope, interaction)
    identity = input_identity(isotope, interaction)
    found = _stored(cache, identity, isotope)
    if found is not None:
        return found
    elastic, script, python = _paths()
    request = {"mu2e": str(script), "elastic": str(elastic), "y": Y_GRID.tolist(),
               "isotopes": [{"symbol": isotope.element, "A": isotope.mass_number,
                             "Z": isotope.atomic_number, "J": isotope.spin,
                             "interaction": interaction}]}
    try:
        done = subprocess.run([str(python), str(DRIVER)], input=json.dumps(request),
                              capture_output=True, text=True, check=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise ResponsesUnavailable(f"the nuclear responses of {isotope.name} did not finish within {TIMEOUT_S:g} s "
                                   "(ADROIT_HAXTON_TIMEOUT_S); nothing was cached") from None
    try:
        computed = json.loads(done.stdout)[isotope.name]
    except (ValueError, KeyError, TypeError):
        raise ResponsesUnavailable(f"the nuclear-response driver gave no responses for {isotope.name}") from None
    result = checked(computed, isotope)
    if input_identity(isotope, interaction) != identity:      # an input replaced while it ran: not kept as either
        raise ResponsesUnavailable(f"an input of {isotope.name}'s nuclear responses changed while they were computed; "
                                   "nothing was cached: compute them again")
    from adroit.core.durable import write_atomic
    write_atomic(cache, json.dumps({"identity": identity, "responses": computed}).encode())
    return result


def _splines(element: str, mass_number: int, atomic_number: int,
             spin: float) -> list[list[list[CubicSpline]]]:
    """The responses' splines, held in memory under the inputs' identity (ED-02: held by the isotope alone, a long-lived
    process had kept the old responses after an input changed)."""
    isotope = Isotope(element=element, mass_number=mass_number, atomic_number=atomic_number,
                      spin=spin, mass_fraction=1.0)
    return _splines_of(element, mass_number, atomic_number, spin, input_identity(isotope))


@lru_cache(maxsize=64)
def _splines_of(element: str, mass_number: int, atomic_number: int, spin: float,
                identity: str) -> list[list[list[CubicSpline]]]:
    isotope = Isotope(element=element, mass_number=mass_number, atomic_number=atomic_number,
                      spin=spin, mass_fraction=1.0)
    table = responses_on_grid(isotope)
    return [[[CubicSpline(Y_GRID, table[k, t, u]) for u in (0, 1)] for t in (0, 1)]
            for k in range(table.shape[0])]


def responses_on_grid(isotope: Isotope, interaction: str | None = None) -> np.ndarray:
    """W_k^{ττ'} on ``Y_GRID``, shape (8, 2, 2, len(Y_GRID))."""
    f = form_factors(isotope, interaction)
    multipoles = sorted({int(key.split("|")[1]) for key in f})
    out = np.zeros((len(PAIRS), 2, 2, Y_GRID.size))
    for k, (left, right) in PAIRS.items():
        for t in (0, 1):
            for u in (0, 1):
                out[k, t, u] = 0.25 * sum(f.get(f"{left}|{j}|{t}", 0.0) * f.get(f"{right}|{j}|{u}", 0.0)
                                          for j in multipoles)
    return out


def responses(isotope: Isotope, q_gev: np.ndarray, b_fm: float) -> np.ndarray:
    """W_k^{ττ'}(q) for the isotope, shape (8, 2, 2, len(q)); zero beyond the tabulated y."""
    if density_matrix_file(isotope) is None:
        raise ResponsesUnavailable(f"no Haxton–McElvain density matrix for {isotope.name}")
    y = (np.asarray(q_gev, dtype=float) * b_fm / (2.0 * HBARC_GEV_FM)) ** 2
    splines = _splines(isotope.element, isotope.mass_number, isotope.atomic_number, isotope.spin)
    inside = y <= Y_GRID[-1]
    out = np.zeros((len(PAIRS), 2, 2, y.size))
    for k in range(len(PAIRS)):
        for t in (0, 1):
            for u in (0, 1):
                out[k, t, u] = np.where(inside, splines[k][t][u](np.minimum(y, Y_GRID[-1])), 0.0)
    return out
