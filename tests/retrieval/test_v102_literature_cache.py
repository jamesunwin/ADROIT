"""LT16-03 (1.0.2): the literature cache keeps the depth fetched with each query's results; a later call asking for
more fetches more, one asking for fewer is sliced, and a short answer is kept as the whole answer. Offline."""
from __future__ import annotations

import json

from adroit.retrieval import literature
from adroit.retrieval.literature import Abstract, CandidateSketch

CANDIDATE = CandidateSketch(label="O1s@100", interaction="spin-independent", mass_gev=100.0)


def _fetcher(available: int):
    calls = []

    def fetch(query: str, n: int) -> list[Abstract]:
        calls.append(n)
        return [Abstract(arxiv_id=f"{abs(hash(query)) % 10_000}.{i:05d}", title=f"t{i}", query=query)
                for i in range(min(n, available))]
    return fetch, calls


def _per_query(found: list[Abstract]) -> dict[str, int]:
    out: dict[str, int] = {}
    for a in found:
        out[a.query] = out.get(a.query, 0) + 1
    return out


def test_one_then_five_fetches_more_and_five_then_one_slices(tmp_path) -> None:
    cache, queries = tmp_path / "cache.json", len(literature.queries(CANDIDATE))
    fetch, calls = _fetcher(available=10)
    assert set(_per_query(literature.search(CANDIDATE, fetch, cache, per_query=1)).values()) == {1}
    assert set(_per_query(literature.search(CANDIDATE, fetch, cache, per_query=5)).values()) == {5}
    assert calls == [1] * queries + [5] * queries                 # deeper: fetched again
    assert set(_per_query(literature.search(CANDIDATE, fetch, cache, per_query=1)).values()) == {1}
    assert set(_per_query(literature.search(CANDIDATE, fetch, cache, per_query=5)).values()) == {5}
    assert len(calls) == 2 * queries                               # shallower and same depth: from the cache


def test_a_short_answer_is_the_whole_answer_at_any_depth(tmp_path) -> None:
    cache, queries = tmp_path / "cache.json", len(literature.queries(CANDIDATE))
    fetch, calls = _fetcher(available=2)
    literature.search(CANDIDATE, fetch, cache, per_query=5)
    assert set(_per_query(literature.search(CANDIDATE, fetch, cache, per_query=20)).values()) == {2}
    assert calls == [5] * queries                                  # never fetched again
    entry = next(iter(json.loads(cache.read_text()).values()))
    assert entry["depth"] == 5 and len(entry["results"]) == 2
