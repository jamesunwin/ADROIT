"""AL4-13 (b) and (c) (1.0.2, 2026-11-27): the generator's own Lagrangian for a Dirac singlet and a complex neutral
scalar audits valid, and a coupling written with a name SymPy owns (Lambda, E, beta, gamma, S, N, Q) is read."""
from __future__ import annotations

import pytest

from adroit.core.arithmetic import formula_expr
from adroit.core.model_spec import FieldRole, ModelField, ModelSpec, Phase
from adroit.model_building import usable_models as um
from adroit.model_building.audit import audit, coupling_dimension
from adroit.orchestrator import ideas


def _generated(complex_scalar: bool) -> ModelSpec:
    chi = ModelField(name="chi", role=FieldRole.dark_matter, spin=0.5, mass_gev=100.0, dark_parity=-1)
    phi = ModelField(name="phi", role=FieldRole.mediator, spin=0, mass_gev=300.0, dark_parity=1,
                     self_conjugate=not complex_scalar)
    named, notes = um.canonical_fields([chi, phi])
    return ideas.from_fields(ModelSpec(name="m", phase=Phase.unbroken, fields=named, assumptions=notes)).general


@pytest.mark.parametrize("complex_scalar", [True, False])
def test_the_generated_dirac_singlet_with_a_neutral_scalar_audits_valid(complex_scalar) -> None:
    """(b): a complex scalar's χ̄χφ (scalar and pseudoscalar) had no + h.c., four hermiticity problems; a real
    scalar's stay hermitian as written."""
    spec = _generated(complex_scalar)
    report = audit(spec)
    assert report.valid, report.problems
    yukawas = [t for t in spec.terms if {o.field for o in t.fields} == {"chi", "phi"} and len(t.fields) == 3
               and any(o.conjugate for o in t.fields if o.field == "chi")
               and not all(o.conjugate for o in t.fields if o.field == "chi")]
    assert yukawas and all(t.plus_hc == complex_scalar for t in yukawas)


@pytest.mark.parametrize("name", ["Lambda", "E", "beta", "gamma", "S", "N", "Q"])
def test_a_name_sympy_owns_is_read_as_the_model_s_symbol(name) -> None:
    """(c): ``c/Lambda`` had not been read (SymPy's Lambda), so its dimension was None and the EFT checks skipped."""
    assert {str(s) for s in formula_expr(f"c/{name}**2").free_symbols} == {"c", name}
    spec = ModelSpec.model_validate(dict(name="m", phase="unbroken",
        fields=[dict(name="chi", role="dark_matter", spin=0.5, mass_gev=100.0, dark_parity=-1),
                dict(name="q", role="mediator", spin=0.5, mass_gev=500.0, dark_parity=1)],
        couplings=[dict(name="c", value=1.0, mass_dimension=0), dict(name=name, value=1000.0, mass_dimension=1)],
        terms=[dict(fields=[dict(field="chi", conjugate=True), dict(field="chi"), dict(field="q", conjugate=True),
                            dict(field="q")], lorentz="scalar", coupling=f"c/{name}**2", text="four-fermion")]))
    assert coupling_dimension(spec, spec.terms[0]) == -2.0


def test_the_imaginary_unit_and_pi_stay_sympy_s() -> None:
    import sympy
    assert formula_expr("I*g*pi").has(sympy.I) and formula_expr("I*g*pi").has(sympy.pi)


def _real_components(spec, term):
    """The term alone at coefficient 1, as its vertex in the complex scalar's real components (Re φ, Im φ), flattened
    to real numbers."""
    import numpy as np
    from adroit.core.model_spec import ModelCoupling
    from adroit.model_building import gauge_basis as gb
    names = {str(s) for s in formula_expr(term.coupling).free_symbols}
    b = gb.build(spec.model_copy(update={"terms": [term], "couplings": [ModelCoupling(name=n, value=1.0)
                                                                         for n in names]}))
    part = {c.part: i for i, c in enumerate(b.comp.coordinates) if c.field == "phi"}
    v = b.fermion[(0, 1)]
    flat = np.concatenate([np.ravel(np.asarray(v.get((part[k],), 0), dtype=complex)) for k in ("re", "im")])
    return np.concatenate([flat.real, flat.imag])


def test_a_complex_scalar_s_dirac_yukawas_span_both_real_components() -> None:
    """The auditor's B2-10 (high): with real coefficients, χ̄Γχφ + h.c. and χ̄Γχφ* + h.c. both couple Re φ alone, so the four
    generated coefficients spanned two directions and Im φ was reached by none. With i on the φ* operator they span all
    four (scalar and pseudoscalar, on Re φ and Im φ), and a hand-written chiral term with a complex coefficient lies in
    their span."""
    import numpy as np
    spec = _generated(True)
    dirac = [t for t in spec.terms if {o.field for o in t.fields} == {"chi", "phi"} and len(t.fields) == 3
             and sum(o.conjugate for o in t.fields if o.field == "chi") == 1]
    assert len(dirac) == 4 and all(t.plus_hc for t in dirac)
    generated = np.array([_real_components(spec, t) for t in dirac])
    assert np.linalg.matrix_rank(generated, tol=1e-9) == 4
    on_im = [t.coupling for t, row in zip(dirac, generated) if np.abs(row[[1, 3]]).max() > 1e-9]          # Im φ: (Re, Im) of its entry
    assert len(on_im) == 2 and all(c.startswith("I*") for c in on_im)
    chiral = [_real_components(spec, dirac[0].model_copy(update={"lorentz": "chiral", "coupling": c}))
              for c in ("y", "I*y", "y*(1 + 2*I)")]
    assert np.linalg.matrix_rank(np.vstack([generated, *chiral]), tol=1e-9) == 4       # within the span
    assert audit(spec).valid


@pytest.mark.parametrize("pattern, vev, splits", [
    ([False] * 4, 10.0, True), ([False] * 3, 10.0, True),            # B2-13: around ⟨S⟩ ≠ 0 they are quadratic in S
    ([False] * 4, None, False), ([False] * 3, None, False),          # UO-12: at zero vacuum, no mass term
    ([False] * 2, None, True)])
def test_a_number_breaking_term_splits_where_the_vacuum_expanded_hessian_does(pattern, vev, splits) -> None:
    """The auditor's B2-13 (medium): ``splits_mass`` ignored the field's own vacuum value: S⁴ + h.c. with ⟨S⟩ = 10 GeV gives
    S's components 8.94 and 12.65 GeV, while the note said it adds no mass term. The statement is checked against the
    real spectrum's vacuum-expanded Hessian: two unequal masses for S where it splits, one where it does not."""
    import numpy as np
    from adroit.core.model_spec import ModelCoupling, ModelTerm, Occurrence
    from adroit.model_building import gauge_basis as gb
    from adroit.model_building.spectrum import solve_vacuum, vacuum

    def term(conjugates, coupling, hc=False):
        return ModelTerm(fields=[Occurrence(field="S", conjugate=x) for x in conjugates], lorentz="scalar",
                         coupling=coupling, plus_hc=hc)
    s_field = ModelField(name="S", role=FieldRole.mediator, spin=0, self_conjugate=False, vev_gev=vev)
    chi = ModelField(name="chi", role=FieldRole.dark_matter, spin=0.5, mass_gev=100.0, dark_parity=-1)
    breaking = term(pattern, "k", True)
    if vev:      # V = −80|S|² + |S|⁴ − k(Sⁿ + h.c.): a stable broken vacuum at ⟨S⟩ = 10 GeV
        terms, couplings = [term([False, True], "mu2"), term([False, False, True, True], "lam"), breaking], [
            ModelCoupling(name="mu2", value=80, mass_dimension=2), ModelCoupling(name="lam", value=-1),
            ModelCoupling(name="k", value=0.1, mass_dimension=4 - len(pattern))]
    else:        # V = 2500|S|² − k(Sⁿ + h.c.) at zero vacuum
        terms, couplings = [term([False, True], "mu2"), breaking], [
            ModelCoupling(name="mu2", value=-2500, mass_dimension=2),
            ModelCoupling(name="k", value=0.1, mass_dimension=4 - len(pattern))]
    spec = ModelSpec(name="n", phase=Phase.unbroken, fields=[chi, s_field], couplings=couplings, terms=terms)
    assert um.splits_mass(spec, breaking, "S") is splits
    b = gb.build(spec)
    shifted, _, _ = solve_vacuum(b, vacuum(b))
    masses = np.linalg.eigvalsh(gb.hessian(shifted, len(b.comp.coordinates)))
    s_masses = [m for m, c in zip(np.diag(gb.hessian(shifted, len(b.comp.coordinates))), b.comp.coordinates)
                if c.field == "S"]
    assert len(s_masses) == 2 and (not np.isclose(*s_masses, rtol=1e-6)) is splits, (s_masses, masses)
    note = um._number_notes(spec, [breaking], couplings)[0]
    assert ("are split in mass" in note) is splits and ("adds no mass term" in note) is (not splits)


def test_the_generated_imaginary_yukawas_are_not_flagged_and_a_missing_symbol_still_is() -> None:
    """The auditor's B34-07 (medium): the coefficient audit evaluated I*y as a real expression and flagged the generated
    complex-scalar Yukawas "does not evaluate (unknown symbol 'I')". Evaluated as the Lagrangian reads a term with + h.c.,
    they are not flagged; a coupling naming a symbol the model does not have still is."""
    from adroit.library.interactions.model_checks import coefficient_flags
    spec = _generated(True)
    assert any(t.coupling.startswith("I*") for t in spec.terms)
    assert not [f for f in coefficient_flags(spec) if "'I'" in f]
    broken = spec.model_copy(update={"terms": [spec.terms[0].model_copy(update={"coupling": "I*nowhere"}),
                                               *spec.terms[1:]]})
    assert any("nowhere" in f for f in coefficient_flags(broken))
