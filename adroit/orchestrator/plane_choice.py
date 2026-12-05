"""The model builder's choice of a Track 1 plane for a model on the generic route (OT-01; ``agents.plane``): the
coordinates m_med can be tied to (``portals.generic.tie_candidates``), the paid proposal under an intake session's
budget, its deterministic validation (the tie one of the coordinates, the axes valid for that engine:
``scan_setup.validate_axes``), and the link that opens Track 1's form with it filled in for the person to see and edit.
Nothing is scanned here."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import urlencode

from pydantic import Field

from adroit.core.state import StrictModel

N = 20                      # points per axis of the proposed plane (the form's default)


class PlaneChoice(StrictModel):
    """A validated proposal, saved in its session's folder (``plane_<id>.json``)."""
    choice_id: str
    session_id: str
    reference: str                       # the library revision it is for
    model: str                           # the language model that proposed it
    tie: str
    x: str                               # the axes as the form takes them (``parameter:low:high:log|lin:n``)
    y: str
    reason: str
    proposal: dict = Field(default_factory=dict)          # the answer as given
    created_at: str


def coordinates(spec) -> list[dict]:
    """Each coordinate m_med can be tied to, with what it is and its benchmark value; those whose engine cannot be
    built at its benchmark are left out."""
    from adroit.model_building import generations
    from adroit.parameter_space.portals.generic import GenericModel, tie_candidates
    out = []
    for name, what in tie_candidates(generations.expand(spec)):
        try:
            engine = GenericModel.for_spec(spec, tie=name)
            value = engine.point().m_med
        except (ValueError, KeyError):
            continue
        out.append({"name": name, "what": what, "benchmark": value})
    return out


def _axis(choice, n: int = N):
    from adroit.parameter_space.scan import Axis
    return Axis(parameter=choice.coordinate, low=float(choice.low), high=float(choice.high), log=bool(choice.log), n=n)


def validate(spec, proposal, n: int = N):
    """(engine, x, y) of a proposal, checked deterministically: its tie one of the model's coordinates, its axes two
    distinct active coordinates with finite, ordered, positive bounds for that engine. ValueError otherwise, saying
    why: a proposal outside the model's coordinates is refused, never mended."""
    from adroit.parameter_space.portals.generic import GenericModel
    from adroit.parameter_space.scan_setup import validate_axes
    engine = GenericModel.for_spec(spec, tie=proposal.tie)
    x, y = _axis(proposal.x, n), _axis(proposal.y, n)
    validate_axes(engine, x, y)
    engine.at(engine.point())
    return engine, x, y


def propose(service, session_id: str, reference: str, llm=None) -> PlaneChoice:
    """The model builder's plane for ``reference``, paid under the intake session ``session_id``'s cap (``llm``: an
    offline fake in tests), validated and saved. A model the library's engines compute keeps its engine's plane: it is
    refused here, as is a model with no coordinate to tie."""
    from adroit.agents.plane import propose as ask
    from adroit.core.checkpoint import run_lock
    from adroit.library.personal import Catalog
    from adroit.parameter_space.classify import classify
    from adroit.parameter_space.portals.generic import GenericModel
    from adroit.ui.forms import axis_text
    spec = Catalog().load(reference).spec
    engine, point, _ = classify(spec)
    if not isinstance(engine, GenericModel):
        raise ValueError("this model is computed by a library engine, whose own plane applies; the model builder's "
                         "choice is for models on the generic route")
    found = coordinates(spec)
    if not found:
        raise ValueError("this model has no coordinate m_med can be tied to: no mediator mass, vector massive through "
                         "a vacuum value or positive coupling")
    s = service.session(session_id)
    with run_lock(service.folder(session_id)):
        client = service._session_llm(session_id, s, False, llm)
        answer = ask(client, s.model, spec.model_dump(mode="json"), found,
                     {"m_chi": point.m_chi, "m_med": point.m_med, "m_med_is": engine.tied or "nothing"})
    _, x, y = validate(spec, answer)
    data = answer.model_dump(mode="json")
    choice_id = hashlib.sha256(json.dumps({"reference": reference, **data}, sort_keys=True).encode()).hexdigest()[:16]
    choice = PlaneChoice(choice_id=choice_id, session_id=session_id, reference=reference, model=s.model,
                         tie=answer.tie, x=axis_text(x.model_dump()), y=axis_text(y.model_dump()), reason=answer.reason,
                         proposal=data, created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    from adroit.core.durable import write_atomic
    write_atomic(service.folder(session_id) / f"plane_{choice_id}.json", choice.model_dump_json(indent=1))
    return choice


def form_link(choice: PlaneChoice) -> str:
    """Track 1's form with the proposal filled in, the model chosen, for the person to see and edit."""
    return "/new/track1?" + urlencode({"catalog": choice.reference, "tie": choice.tie, "x": choice.x, "y": choice.y})


def command(choice: PlaneChoice) -> str:
    """The equivalent command line."""
    return f"adroit track1 {choice.reference} --tie {choice.tie} --x {choice.x} --y {choice.y}"
