"""The workbench's and the reports' glossary: each term a reader meets, said plainly (the workbench's tooltips,
``ui.style``; the reports' "Terms used", ``orchestrator.plain_summary.terms``: OB-09)."""
from __future__ import annotations

GLOSSARY = {
    "Ωh²": "the dark matter's relic density today; the observed value is 0.120 ± 0.001 (Planck 2018)",
    "thermal contour": "the masses and couplings where freeze-out gives exactly the observed Ωh²",
    "background-only simulations": "simulated experiments with background only and no signal (\"toys\"); they correct "
                                   "the significance for the many masses and models tried. More give a more precise "
                                   "p-value, down to about 1 over their number, and take longer",
    "null searches": "experiments that saw no excess; a candidate that explains the signal must not be excluded by "
                     "them",
    "operator": "a non-relativistic effective interaction (O1, O4, …) between dark matter and nucleons; the library's "
                "interactions are combinations of them",
    "splitting": "the mass difference between the dark matter and a heavier partner it scatters into (inelastic "
                 "scattering), in keV",
    "profile": "your choice of which experimental results a run uses: the packaged ones, with your reviewed private "
               "limits added or substituted",
    "revision": "one saved, immutable version of a model; editing a model saves a new revision and keeps the old one",
    "route": "what computes a model: a validated library engine, or the generic route from its own Lagrangian",
    "verdict": "viable, viable pending, excluded, pending, overabundant or underabundant, judged on the thermal "
               "contour",
    "record": "a published constraint, transcribed from its paper and verified by a person before it is used",
    "dossier": "a structured reading of an experiment's paper: each value with its unit, status and source location",
    "eligibility": "whether a fitted point is also a physical model that survives the other constraints",
    # the reports' own terms, which they had used without a meaning (OB-09, the owner, 2026-11-19)
    "NR reference": "the fit of a candidate's non-relativistic interaction with its strength left free: how well the "
                    "spectrum's shape describes the events, before the model's own couplings are imposed",
    "μ": "the fitted signal strength relative to the reference: μ = 1 is the model's stated couplings",
    "physical band": "at each mass, the fit with the model's own coupling varied within its allowed range and the "
                     "other couplings fixed",
    "√q0": "a local significance against background alone, from the likelihood-ratio statistic q0 (Z ≈ √q0)",
    "identifiable": "whether the data pin the fitted coupling down; a flat likelihood does not",
    "perturbative branch": "the range of a coupling where perturbation theory holds (|g| below about √(4π)), on the "
                           "sign the model states",
    "global significance": "the largest excess found, corrected for the many masses and candidates tried "
                           "(look-elsewhere); it belongs to the whole search, not to one candidate",
    "local significance": "how far one candidate's fit at one mass is from background alone, before correcting for "
                          "the others tried",
    "ΔAIC": "the difference in Akaike's information criterion from the best candidate; within 2, candidates have "
            "comparable statistical support from these data (a ranking, not a test that they are the same)",
}
