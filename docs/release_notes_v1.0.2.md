# ADROIT 1.0.2: release notes

An update to ADROIT 1.0.1. The scope of the release is described in the 1.0.0 notes
([`release_notes_v1.0.0.md`](release_notes_v1.0.0.md)); this file lists what 1.0.2 updates. The paper is
[arXiv:2611.38197](https://arxiv.org/abs/2611.38197). A study saved with an earlier version keeps its stored results:
re-run it to apply the updates.

## Physics

- The CMB bound for a model scanned in a coupling uses the dark matter's physical mass.
- A spin-dependent comparison rescaled between nucleons carries a 15% band: a point within it of its limit is undecided.
- Collider searches through SModelS use the largest finite ratio.
- The revised xenon nuclear responses are required wherever they are computed, and their cache follows its inputs.
- User-built models: the relic calculation's treatment of narrow resonances, of bosons that do not couple to the dark
  matter, and of a second dark state's decay to the dark matter is updated.
- Model building: Majorana and complex-scalar Yukawa terms and the solver for the dark matter's mass are updated.
- Global significance keeps its finite-toy bound, in the report, on the page and in an exported bundle.
- Each dwarf galaxy is evaluated at its own speed, from its measured stellar dispersion (in runs that admit records
  awaiting verification).

## Models and studies

- An inelastic candidate from Signal best fits can be promoted to a model: pseudo-Dirac dark matter with a baryonic Z′.
- The inelastic dark photon is available in Explain a signal.
- A user-built model can be scanned against a mediator's mass, a vector's mass from a vacuum value, or a coupling.
- A study can be named when it is started (`--name` on the command line).
- An interrupted Explain a signal run resumes (`adroit single-idea --resume`).

## Workbench

- The relic curve on a parameter plane is drawn through the refined solutions, branch by branch.
- A study is marked a favourite with its star, and a large study shows its verdict in the Studies list.
- Reports open with a plain summary and a list of terms.
- One press of a paid button starts one run.
- Updates to the record check, deleting studies, Scan and a study's notes.

## Data and citation

- Every stored limit table and halo validation is regenerated, and PICO-60's validation certificate rewritten.
  XENONnT's tables are 6–7% stronger above about 50 GeV, from a new set of DIAMX templates; the others are unchanged.
- The README and the citation guide give the paper's citation.

## Validation

The full release checks passed on this release before publication (2026-12-05).
