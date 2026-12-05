"""The agent-workflows audit's AW-02 (2026-11-30): constraint discovery reads the shared literature cache in the form
``literature.search`` writes now ({"depth", "results"}, LT16-03) as well as the earlier bare list; it had copied the
newer form whole as the abstracts, and its relevance stage failed on it, left "running"."""
from __future__ import annotations

import json

import pytest

from adroit.agents.llm import FakeLLMClient
from adroit.core.config import get_settings
from adroit.orchestrator import constraint_discovery as cd
from adroit.retrieval import literature
from tests.orchestrator.test_constraint_discovery import (HINV, PDF_SHA, TABLE_SHA, _abstracts, _answer, _model,
                                                          _proposals, service)  # noqa: F401 - the fixture

ROW = _abstracts("q", 5)[0].model_dump()
OTHER = {**ROW, "arxiv_id": "2599.00001", "title": "Another paper"}


def _session(service, tmp_path, entry):  # noqa: F811
    """A session whose every query's shared-cache entry is ``entry`` (None: no cache), run through every stage."""
    path, _ = _model(tmp_path)
    s = service.start(str(path), cd.Options(budget=1.0, domain={"m_chi": (10.0, 60.0)}))
    fetched = []
    real = service.abstracts
    service.abstracts = lambda q, n: fetched.append(q) or real(q, n)
    if entry is not None:
        cache = get_settings().data_dir / "literature_cache.json"
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({q: entry for q in cd.queries(s.domain)}))
    llm = FakeLLMClient([_proposals(), _answer(f"discovery_{HINV[:8]}", TABLE_SHA, PDF_SHA)])
    return s, service.run(s.session_id, llm=llm), fetched


@pytest.mark.parametrize("entry, read, fetches", [
    ({"depth": literature.PER_QUERY, "results": [ROW, OTHER]}, 2, False),      # the form written now
    ([ROW, OTHER], 2, False),                                                 # the earlier form
    ({"depth": literature.PER_QUERY, "results": []}, 0, False),               # an answer with nothing in it
    ({"depth": 1, "results": [OTHER]}, 1, True),                              # cut shorter than asked: fetched
    ("not an entry", 1, True),                                                # not either form: fetched, never read
    ({"depth": 5, "results": ["not an abstract"]}, 1, True),
    # The auditor's AWR-02: a row with an id alone, an invalid year or an extra field is not an abstract either
    ({"depth": 5, "results": [{"arxiv_id": "2501.00001"}]}, 1, True),
    ([{**ROW, "year": "not a year"}], 1, True),
    ({"depth": 5, "results": [{**ROW, "unexpected": 1}]}, 1, True),
    ([{"arxiv_id": "2501.00001"}], 1, True)],
    ids=["new_form", "bare_list", "empty", "shallower", "malformed", "not_abstracts", "id_alone", "bad_year",
         "extra_field", "id_alone_bare_list"])
def test_discovery_reads_the_shared_cache_in_either_form(service, tmp_path, entry, read,  # noqa: F811
                                                       fetches) -> None:
    s, state, fetched = _session(service, tmp_path, entry)
    assert state["search"]["status"] == "done" and state["relevance"]["status"] == "done", state
    rows = json.loads((service.folder(s.session_id) / "literature.json").read_text())["queries"]
    assert all(len(r) == read for r in rows.values()) and bool(fetched) is fetches
    assert f"{sum(map(len, rows.values()))} abstracts" in state["search"]["detail"]


def test_an_unexpected_error_fails_its_stage_by_name_never_left_running(service, tmp_path,  # noqa: F811
                                                                        monkeypatch) -> None:
    """AW-02: a TypeError had left the relevance stage "running". Any error fails its stage, named, and is raised."""
    monkeypatch.setattr(service, "_relevance", lambda s, llm: (_ for _ in ()).throw(TypeError("a bad entry")))
    path, _ = _model(tmp_path)
    s = service.start(str(path), cd.Options(budget=1.0, domain={"m_chi": (10.0, 60.0)}))
    with pytest.raises(TypeError):
        service.run(s.session_id, llm=FakeLLMClient([]))
    stage = json.loads((service.folder(s.session_id) / "state.json").read_text())["relevance"]
    assert stage["status"] == "failed" and stage["detail"] == "TypeError: a bad entry"
