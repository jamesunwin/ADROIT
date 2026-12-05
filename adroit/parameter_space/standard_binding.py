"""A standard-library model's typed form, read with its own engine (OB-11, 2026-11-24).

For most standard entries a general map (``classify``) already computes the typed benchmark with the entry's engine;
those are left to it. For the rest (``benchmarks.TypedBenchmark.bind``) no general map does: the fermion and vector
Higgs portals, the singlet mixing with the Higgs, the Z portals, the gauged B − L and L_μ − L_τ, the inert doublet,
the 2HDM+a and the Dirac 5-plet. Such a typed model is read here, when it is the entry's own: its name is the entry's
and its structure (fields, interactions, couplings' names and dimensions) is the entry's benchmark's exactly. Its
couplings' and masses' values may differ (that is the point of choosing one and editing its numbers); a model whose
Lagrangian was edited is not the entry's and goes to the general maps.

Each engine slot is a formula of the model's couplings and field masses (``slots``); a coupling the engine holds
(``held``) must keep its value, or the model is refused with the reason, never computed as if it had it. An entry
Explain a signal cannot compute (``unsupported``) is refused with what it would need."""

from __future__ import annotations

import math

from adroit.core.model_spec import FieldRole, ModelSpec
from adroit.parameter_space.relations import CouplingRelation


def _entry(spec: ModelSpec):
    """The bound standard entry ``spec`` is: by its name; or, for an entry Explain a signal refuses (``unsupported``)
    or one a general map would read as another model (``structural``), by its structure too, so that renaming it can
    neither escape the refusal nor be computed as that other model (the signal/DD audit's R9-04: a renamed copy of the
    inelastic dark photon had been computed as an elastic dark photon; since SM-01 it is bound and computed inelastic).
    A renamed copy of any other entry is not the entry and goes to the general maps, as before (OB-11)."""
    from adroit.parameter_space import library
    entry = library.BY_ID.get(spec.name)
    if entry is not None and entry.typed.bind:
        return entry
    shape = structure(spec)
    matches = [e for e in _bound_entries() if (e.typed.unsupported or e.typed.structural)
               and _structure_of(e.id) == shape]
    return matches[0] if len(matches) == 1 else None


def _bound_entries() -> list:
    from adroit.parameter_space import library
    return [e for e in library.BY_ID.values() if e.typed.bind]


_STRUCTURES: dict[str, tuple] = {}


def _structure_of(entry_id: str) -> tuple:
    from adroit.parameter_space import library
    if entry_id not in _STRUCTURES:
        _STRUCTURES[entry_id] = structure(library.BY_ID[entry_id].benchmark_spec())
    return _STRUCTURES[entry_id]


def structure(spec: ModelSpec) -> tuple:
    """What makes a typed model this model, its numbers aside: the phase, the fields (all but their masses), the
    interactions (all but their display text) and the couplings' names and dimensions."""
    fields = tuple(sorted((f.name, f.role.value, f.spin, f.self_conjugate, f.chirality, f.generations,
                           f.charges.su3, f.charges.su2, f.charges.hypercharge, f.charges.electric_charge,
                           tuple(sorted(f.charges.extra.items())), f.dark_parity) for f in spec.fields))
    terms = tuple(sorted((tuple((o.field, o.conjugate) for o in t.fields), t.lorentz, t.coupling.replace(" ", ""),
                          t.plus_hc, t.indices, repr(t.flavour)) for t in spec.terms))
    couplings = tuple(sorted((c.name, c.mass_dimension) for c in spec.couplings))
    # its physics contracts; a fit range (``physical_fit``) is how a fit is run, not the model, and is left out
    # (the auditor's OI-01: adding one had made the inelastic dark photon another model, computed elastic)
    contracts = (spec.vector_currents, spec.scalar_potential, spec.scalar_running, spec.chemical_equilibrium)
    return spec.phase.value, spec.yukawa, fields, terms, couplings, tuple(c is None for c in contracts)


def _renamed(spec: ModelSpec, mapping: dict[str, str]) -> ModelSpec:
    """``spec`` with its couplings renamed by ``mapping``, in their list and in every term's formula."""
    import re
    pattern = re.compile(r"\b(" + "|".join(map(re.escape, mapping)) + r")\b") if mapping else None
    terms = [t.model_copy(update={"coupling": pattern.sub(lambda m: mapping[m.group(1)], t.coupling)})
             for t in spec.terms] if pattern else spec.terms
    couplings = [c.model_copy(update={"name": mapping.get(c.name, c.name)}) for c in spec.couplings]
    return spec.model_copy(update={"terms": terms, "couplings": couplings})


def anonymous(spec: ModelSpec) -> str:
    """``structure`` of the fields and terms with every coupling's name erased (the couplings compared apart,
    ``_declares``): two models equal here differ at most in what their couplings are called, which stands where, and
    which further couplings they declare (the auditor's OIR-04: an added unused coupling had escaped the comparison, and more
    than six couplings were not compared; this one has no limit, and errs towards a refusal, never another model)."""
    erased = _renamed(spec, {c.name: "_coupling" for c in spec.couplings}).model_copy(update={"couplings": []})
    return repr(structure(erased))


def _used(spec: ModelSpec) -> list:
    """The couplings some term's formula names, in their declared order."""
    import re
    formulas = " ".join(t.coupling for t in spec.terms)
    return [c for c in spec.couplings if re.search(r"\b" + re.escape(c.name) + r"\b", formulas)]


RENAMED, UNSETTLED, TIED = "renamed", "unsettled", "tied"
MAX_CORRESPONDED = 8                 # couplings in terms: an entry's are fewer, so a model of more is none renamed


def correspondence(spec: ModelSpec, entry_spec: ModelSpec) -> str:
    """Whether ``spec`` is the entry's model with its couplings renamed (the auditor's OS-06: every name had been erased to
    one token, so a model sharing one coupling between two terms matched one with two, and any further declaration of
    the splitting's dimension was read as the inelastic splitting, Δ, which stands in no term):

    - ``RENAMED``: one renaming of the couplings in its terms, each to one of the same dimension, gives the entry's
      fields and terms, and the entry's couplings that stand in no term (its engine's slots) are declared by name;
    - ``UNSETTLED``: so, but a slot is declared only as some other coupling of its dimension that no term uses: either
      this entry renamed, or another model declaring a coupling it does not use; which, the model does not establish;
    - ``TIED``: its fields and terms are the entry's, and its slots are declared, but no one renaming gives its terms
      (a coupling shared between terms): not the entry renamed, and not shown to be another model (the auditor's OT2-02:
      the general map had then computed the inelastic dark photon elastic, its splitting discarded);
    - "" otherwise."""
    from collections import Counter
    from itertools import permutations
    if anonymous(spec) != anonymous(entry_spec):
        return ""
    theirs, mine = _used(entry_spec), _used(spec)
    used = {c.name for c in mine}
    spare = {c.name: c.mass_dimension for c in spec.couplings if c.name not in used}
    slots = [c for c in entry_spec.couplings if c not in theirs]
    target = repr(structure(spec.model_copy(update={"couplings": []})))
    if len(theirs) != len(mine) or len(mine) > MAX_CORRESPONDED or not any(
            all(a.mass_dimension == b.mass_dimension for a, b in zip(theirs, order)) and
            repr(structure(_renamed(entry_spec, {a.name: b.name for a, b in zip(theirs, order)})
                           .model_copy(update={"couplings": []}))) == target
            for order in permutations(mine)):
        declared = not (Counter(c.mass_dimension for c in slots) - Counter(spare.values()))
        return TIED if declared else ""
    if all(spare.get(c.name) == c.mass_dimension for c in slots):
        return RENAMED
    if not (Counter(c.mass_dimension for c in slots) - Counter(spare.values())):
        return UNSETTLED
    return ""


def renamed_entry(spec: ModelSpec):
    """(the structurally bound entry (``structural`` or ``unsupported``) ``spec`` is, its couplings renamed, and
    ``correspondence``'s answer); None otherwise (the auditor's OI-01: ``g_D`` consistently renamed had sent the inelastic
    dark photon to the elastic one). Asked of a model that is not an entry's own (``is_entry``), whatever its name."""
    candidates = [e for e in _bound_entries() if e.typed.unsupported or e.typed.structural]
    matches = [(e, found) for e in candidates if (found := correspondence(spec, e.benchmark_spec()))]
    return matches[0] if len(matches) == 1 else None


def is_entry(spec: ModelSpec) -> bool:
    """Whether ``spec`` is its library entry's bound typed model (name and structure), whatever its numbers."""
    entry = _entry(spec)
    return entry is not None and structure(spec) == structure(entry.benchmark_spec())


def _value(spec: ModelSpec, formula: str) -> float:
    from adroit.library.interactions import derivation
    value = derivation.evaluate_expression(formula, derivation.symbol_table(spec))
    if not math.isfinite(value):
        raise ValueError(f"{formula} is not finite")
    return float(value)


def bind(spec: ModelSpec):
    """(the entry's engine, its point, notes) for a standard entry's own bound typed model; None for any other model.
    Raises ``classify.Unsupported`` for an entry Explain a signal cannot compute, a held coupling edited, or a value
    missing."""
    from adroit.parameter_space.classify import Unsupported
    if not is_entry(spec):
        found = renamed_entry(spec)
        if found is not None:                # never read as another model by a general map (OI-01)
            renamed, how = found
            names = ", ".join(c.name for c in renamed.benchmark_spec().couplings)
            if how == TIED:
                slots = ", ".join(c.name for c in renamed.benchmark_spec().couplings
                                  if c not in _used(renamed.benchmark_spec()))
                raise Unsupported(f"which model this is is not established: its fields and terms are "
                                  f"{renamed.title}'s, but its couplings do not stand one to one for that model's "
                                  f"({names}): a coupling shared between terms is not computed as {renamed.title}, "
                                  f"and another map would ignore {slots or 'its slots'}. Give each term its own "
                                  "coupling, named as the library does, or remove what makes it that model (OT2-02)")
            if how == RENAMED:
                raise Unsupported(f"this is {renamed.title} with its couplings renamed: name them as the library "
                                  f"does ({names}), so that it is computed with its own engine; another map would "
                                  "read it as a different model")
            slots = ", ".join(c.name for c in renamed.benchmark_spec().couplings
                              if c not in _used(renamed.benchmark_spec()))
            raise Unsupported(f"which model this is is not established: it is {renamed.title} with its couplings "
                              f"renamed ({names}; {slots} stands in no term), or a model declaring a coupling that "
                              "no term uses. For the first, name its couplings as the library does; for any other, "
                              "remove the coupling no term uses (OS-06)")
        return None
    entry = _entry(spec)
    typed = entry.typed
    if typed.unsupported:
        raise Unsupported(f"{entry.title}: {typed.unsupported}")
    values = {c.name: c.value for c in spec.couplings}
    missing = [n for n, v in values.items() if v is None or not math.isfinite(v)]
    if missing:
        raise Unsupported(f"{entry.title}: the coupling {', '.join(missing)} needs a finite value")
    for name, held in typed.held.items():
        if not math.isclose(values[name], held, rel_tol=1e-12, abs_tol=0):
            raise Unsupported(f"{entry.title}: its engine holds {name} = {held:g}; another value ({values[name]:g}) "
                              "is not computed by it")
    dm = spec.dark_matter
    mediators = [f for f in spec.fields if f.role is FieldRole.mediator]
    if dm.mass_gev is None or (mediators and mediators[0].mass_gev is None):
        raise Unsupported(f"{entry.title}: every new field needs its mass")
    _held_fields(spec, entry, typed, dm, mediators)
    update = {"m_chi": dm.mass_gev}
    if mediators:
        update["m_med"] = mediators[0].mass_gev
    try:
        update |= {slot: _value(spec, formula) for slot, formula in typed.slots.items()}
    except (ValueError, ArithmeticError, KeyError) as error:
        raise Unsupported(f"{entry.title}: its engine's parameters cannot be read: {error}") from None
    point = entry.point.model_copy(update=update)
    notes = [f"the standard library's {entry.id}, read with its own engine ({type(entry.model_class).__name__}): "
             + ", ".join(f"{slot} = {formula}" for slot, formula in typed.slots.items())]
    return entry.model_class.model_copy(deep=True), point, notes


def _held_fields(spec: ModelSpec, entry, typed, dm, mediators) -> None:
    """Every supplied physical value is followed or refused, never silently replaced by the engine's (the signal/DD
    audit's R9-03: a Z mass of 1000 GeV had been computed at 91.19, and a VEV given to the inert doublet's odd scalar
    as the unbroken inert vacuum). Followed: the dark matter's and the first mediator's masses and any mass a slot
    formula reads (``m_<field>``). Held: every other field's mass, and every field's vacuum value, as the benchmark
    declares them."""
    import re

    from adroit.parameter_space.classify import Unsupported
    own = {f.name: f for f in entry.benchmark_spec().fields}
    formulas = " ".join(typed.slots.values())
    followed = {dm.name} | ({mediators[0].name} if mediators else set()) | {
        name for name in own if re.search(rf"\bm_{re.escape(name)}\b", formulas)}

    def same(a, b) -> bool:
        if a is None or b is None:
            return a is b
        if isinstance(a, list) or isinstance(b, list):
            return isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and all(
                math.isclose(x, y, rel_tol=1e-12, abs_tol=0) for x, y in zip(a, b))
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=0)
    for f in spec.fields:
        b = own.get(f.name)
        if b is None:
            continue
        if not same(f.vev_gev, b.vev_gev):
            raise Unsupported(f"{entry.title}: its engine computes the benchmark's vacuum ({f.name}'s vev: "
                              f"{'none' if b.vev_gev is None else f'{b.vev_gev:g} GeV'}); another ({f.vev_gev}) "
                              "changes the model, and is not computed by it")
        if f.name not in followed and not (same(f.mass_gev, b.mass_gev) and same(f.masses_gev, b.masses_gev)):
            given = f.masses_gev if f.masses_gev is not None else f.mass_gev
            held = b.masses_gev if b.masses_gev is not None else b.mass_gev
            where = f"{held} GeV" if held is not None else "its Standard Model or engine value (not stated)"
            raise Unsupported(f"{entry.title}: its engine holds {f.name}'s mass at {where}; another ({given} GeV) is "
                              "not computed by it")


def relations(spec: ModelSpec) -> list[CouplingRelation] | None:
    """The engine slots a bound model ties to its fitted coupling (``ties``: g_χ = n_χ g_BL follows g_BL, say);
    None for a model that is not a bound entry."""
    if not is_entry(spec):
        return None
    return [CouplingRelation(derived=d, source=s, factor=_value(spec, f)) for d, s, f in _entry(spec).typed.ties]


def free_coupling(engine) -> bool:
    """Whether the engine has a coupling Explain a signal can fit in its g_χ slot: the electroweak multiplets have only
    gauge interactions, so none (their g_χ slot is read by nothing)."""
    from adroit.parameter_space.portals.multiplet import ElectroweakMultiplet
    from adroit.parameter_space.portals.nplet import ElectroweakNplet
    return not isinstance(engine, (ElectroweakMultiplet, ElectroweakNplet))


def availability(entry) -> tuple[bool, str]:
    """(whether Explain a signal can run the entry's typed benchmark, why not): every entry is listed, with this."""
    from adroit.parameter_space.classify import Unsupported, classify
    spec = entry.benchmark_spec()
    try:
        classify(spec)
    except Unsupported as error:
        return False, str(error)
    return True, ""
