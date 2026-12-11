# ADROIT 1.0.3: release notes

An update to ADROIT 1.0.2. The scope of the release is described in the 1.0.0 notes
([`release_notes_v1.0.0.md`](release_notes_v1.0.0.md)); this file lists what 1.0.3 updates. The paper is
[arXiv:2611.38197](https://arxiv.org/abs/2611.38197).

## Models

- OpenAI's GPT-6.2 Astra (`gpt-6.2-astra`) is available as a primary model and as a checking model.
- Cost caps count GPT-5.6 Sol at its current price, and OpenAI's cache writes.

## Accounts

- OpenAI's requests can be made on your own ChatGPT plan instead of an API key, through your own signed-in Codex:
  `--openai-account codex`, `ADROIT_OPENAI_ACCOUNT=codex`, or the workbench's home page, which has Codex's sign-in and a switch
  ([guide](installation.md#using-your-own-chatgpt-plan-instead-of-an-api-key)).
- `adroit auth status` shows the sign-in; `adroit auth test` makes one small request, and with `--read-check` shows
  that Codex's model cannot read your files.
- A request on a plan is counted against a run's cap at the model's API price, and is billed to no API key.
- In the workbench, with the plan chosen, a paid form opens on the plan's model, and a run that asks only the
  plan's model is approved by "I approve this subscription usage" in place of a dollar budget.

## Validation

The full release checks passed on this release before publication (2026-12-11).
