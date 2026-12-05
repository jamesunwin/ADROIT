"""Simplified models as typed models, and the ones that complete a library card (DM14).

A Track 2 candidate is a nucleon-level interaction (a library card). Promoting
it to a Track 1 study needs a full model that produces it at tree level: an
s-channel mediator between Dirac dark matter and the quarks. The computable
completions (DM13's classes) are:
- a vector mediator (χ̄γ^μχ q̄γ_μq): the spin-independent O1;
- an axial mediator (χ̄γ^μγ⁵χ q̄γ_μγ⁵q): the spin-dependent O4, or L15;
- a scalar mediator with Yukawa-like quark couplings, its dark matter and
  quark couplings each scalar or pseudoscalar: O1 (scalar–scalar), L1–L4,
  and the library's mediator cards.

These completions couple isoscalarly, so an isovector candidate has none
among them. Any other card is promoted only through the model builder's
proposals (an agent, opt-in).
"""

from __future__ import annotations

from adroit.core.model_spec import ModelSpec

KINDS = ("vector", "axial", "scalar", "scalar_pseudoscalar", "pseudoscalar_scalar", "pseudoscalar")
DEFAULT_COUPLINGS = {"vector": (1.0, 0.25), "axial": (1.0, 0.25)}     # (g_χ, g_q); the scalars: (1, 1)

COMPLETIONS = {
    "O1": ["vector", "scalar"], "O4": ["axial"],
    "L01": ["scalar"], "L02": ["scalar_pseudoscalar"], "L03": ["pseudoscalar_scalar"], "L04": ["pseudoscalar"],
    "L15": ["axial"],
    "M_vector": ["vector"], "M_axial": ["axial"], "M_scalar": ["scalar"], "M_pseudoscalar": ["pseudoscalar"],
    "M_scalar_pseudoscalar": ["scalar_pseudoscalar"], "M_pseudoscalar_scalar": ["pseudoscalar_scalar"],
}


def completions(card_id: str, isospin: str = "s") -> list[str]:
    """The computable simplified models that produce a card at tree level (none for an isovector one)."""
    if isospin == "v":
        return []
    return list(COMPLETIONS.get(card_id, []))


def model(kind: str, m_chi: float, m_med: float, g_chi: float | None = None, g_q: float | None = None,
          name: str = "") -> ModelSpec:
    """The typed model of a simplified model (``KINDS``) at a parameter point."""
    if kind not in KINDS:
        raise ValueError(f"unknown simplified model {kind!r}; one of {', '.join(KINDS)}")
    spin1 = kind in ("vector", "axial")
    g_chi0, g_q0 = DEFAULT_COUPLINGS.get(kind, (1.0, 1.0))
    dm_label, q_label = (kind, kind) if spin1 else (
        {"scalar": ("scalar", "scalar"), "pseudoscalar": ("pseudoscalar", "pseudoscalar"),
         "scalar_pseudoscalar": ("scalar", "pseudoscalar"),
         "pseudoscalar_scalar": ("pseudoscalar", "scalar")}[kind])
    mediator = "Zp" if spin1 else "S"
    raw = {
        "name": name or f"{kind}_mediator",
        "stability": "Z2: the dark matter is odd, every other field even",
        "fields": [
            {"name": "chi", "role": "dark_matter", "dark_parity": -1, "spin": 0.5, "mass_gev": m_chi},
            {"name": mediator, "role": "mediator", "dark_parity": 1, "spin": 1.0 if spin1 else 0.0,
             "self_conjugate": True, "mass_gev": m_med},
            {"name": "q", "role": "standard_model", "spin": 0.5},
        ],
        "couplings": [{"name": "g_chi", "value": g_chi0 if g_chi is None else g_chi},
                      {"name": "g_q", "value": g_q0 if g_q is None else g_q}],
        "terms": [
            {"fields": [{"field": "chi", "conjugate": True}, {"field": "chi"}, {"field": mediator}],
             "lorentz": dm_label, "coupling": "g_chi"},
            {"fields": [{"field": "q", "conjugate": True}, {"field": "q"}, {"field": mediator}],
             "lorentz": q_label, "coupling": "g_q" if spin1 else "g_q*m_q/v"},
        ],
    }
    return ModelSpec.model_validate(raw)



# --- the inelastic completion (OB-12, the owner's choice of 2026-12-01) --------------------------------------------
QUARK_FIELDS = (("QL", "L", 2, 1 / 6), ("uR", "R", 1, 2 / 3), ("dR", "R", 1, -1 / 3))


def inelastic_model(m_chi: float, splitting_kev: float, m_med: float = 1000.0, g_chi: float = 1.0, g_q: float = 0.25,
                    name: str = "") -> ModelSpec:
    """A pseudo-Dirac χ with a Z′ coupled to baryon number: the typed model of an isoscalar inelastic O1 candidate.
    A Dirac ψ of mass M with a Majorana mass d/2 (ψψ + h.c.) splits into two Majorana states, m₁ = M − d and
    m₂ = M + d; its vector current to the Z′ becomes off-diagonal, so χ₁N → χ₂N with δ = 2d. The Z′ couples equally
    to every quark (the left doublet and both right-handed quarks, vectorially), so c₁ is isoscalar. The field's
    stated (Dirac) mass M = m_χ + δ/2 and d = δ/2 place m₁ at ``m_chi`` and the splitting at ``splitting_kev``; M is
    the generic route's mass coordinate (it exceeds m₁ by δ/2, a part in 10⁹ at a TeV). Computed on the generic route
    (``portals.generic``: its spectrum, coannihilation relic and inelastic scattering, ``generic_dd``)."""
    delta = splitting_kev * 1e-6
    # every generation of each, stated (the auditor's OIR-01: uR and dR had defaulted to one, so s, c, b and t had lost
    # their right-handed coupling, an axial current in place of a vector one)
    quark_fields = [{"name": f, "role": "standard_model", "spin": 0.5, "chirality": chirality, "generations": 3,
                     "charges": {"su3": "3", "su2": su2, "hypercharge": y}} for f, chirality, su2, y in QUARK_FIELDS]
    raw = {
        "name": name or f"pseudo_dirac_baryonic_zprime_d{splitting_kev:g}keV",
        "phase": "unbroken",
        "stability": "Z2: the dark matter is odd, every other field even",
        "fields": [{"name": "psi", "role": "dark_matter", "spin": 0.5, "dark_parity": -1, "mass_gev": m_chi + delta / 2},
                   {"name": "Zp", "role": "mediator", "spin": 1.0, "self_conjugate": True, "mass_gev": m_med},
                   *quark_fields],
        "couplings": [{"name": "g_chi", "value": g_chi}, {"name": "g_q", "value": g_q},
                      {"name": "d", "value": delta / 2, "mass_dimension": 1}],
        "terms": [
            {"fields": [{"field": "psi"}, {"field": "psi"}], "lorentz": "scalar", "coupling": "-d/2", "plus_hc": True},
            {"fields": [{"field": "psi", "conjugate": True}, {"field": "psi"}, {"field": "Zp"}], "lorentz": "vector",
             "coupling": "g_chi"},
            *[{"fields": [{"field": f, "conjugate": True}, {"field": f}, {"field": "Zp"}], "lorentz": "vector",
               "coupling": "g_q"} for f, *_ in QUARK_FIELDS]],
        # Explain a signal fits g_χ (the dark current's coupling), within its perturbative range (``GenericModel._json``)
        "physical_fit": {"low": 1e-4, "high": 3.5},
    }
    return ModelSpec.model_validate(raw)
