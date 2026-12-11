"""A language model's check of a user-added record (the owner, 2026-11-18, the post-review changes item 2): it
signs the review as the model's only on a passed check; ADROIT decides from its answer, confirming each newer paper
it names; a major defect is re-read by the record assistant and checked again, at most twice, then comes back to the
researcher; a suggestion is applied first. Offline: fake models, a fake literature search and a fake arXiv."""
from __future__ import annotations

import pytest

from adroit.agents.llm import FakeLLMClient
from adroit.agents.record_check import CHECKS, CheckItem, Defect, NewerResult, RecordCheckAnswer
from adroit.constraints.experimental_review import (approve_by_model, bind, current_review, load_review, packet,
                                                    validate)
from adroit.core.config import get_settings
from adroit.core.evidence import SourceEvidence
from adroit.core.pricing import CHECKER_MODELS, DEFAULT_CHECKER, bounded_price
from adroit.core.private_limits import SourceReview
from adroit.evidence.observations import review_label
from adroit.orchestrator.record_check import RecordChecker, confirmed, decide, same_title
from adroit.retrieval.references import Reference, parse_search
from tests.experimental_extraction_fixtures import answer
from tests.orchestrator.test_experimental_extraction import setup
from tests.private_limit_fixtures import fixture

LATER = Reference(kind="arxiv", id="2507.00001", title="Dark matter search results from the full exposure",
                  authors=["A. Author"], year=2025, verified=True)


def verdict(ok: bool = True, newer=()) -> RecordCheckAnswer:
    """A checking model's answer: everything passes, or one major defect in the import."""
    items = [CheckItem(name=name, passed=True, reason="as the source gives it", location="source, p. 1")
             for name in CHECKS]
    defects = [] if ok else [Defect(severity="major", what="the background count", record_says="0.4 events",
                                    source_says="0.5 events (the alternative estimate)", location="source, line 3")]
    return RecordCheckAnswer(
        right_limit=CheckItem(name="right_limit", passed=True, reason="the result the record names"),
        imported_correctly=CheckItem(name="imported_correctly", passed=ok, reason="as the source" if ok else
                                     "the background count differs"),
        checklist=items, defects=defects, newer_results=list(newer), compared_against="the search's papers",
        knowledge_cutoff="2026-01", summary="checked")


def checker(catalog, papers=(LATER,), known=(LATER,)) -> RecordChecker:
    return RecordChecker(catalog, search=lambda query, n: list(papers),
                         lookup=lambda refs: {r.id: r for r in known if r.id in {x.id for x in refs}})


def drafted(tmp_path):
    """An assisted-extraction record (its result "signal"), drafted by Claude Opus 5.5's fake."""
    catalog, r, svc, s = setup(tmp_path)
    step = svc.step(s.session_id, llm=FakeLLMClient([answer(r.sources[0].sha256)]))
    return catalog, r, step.output_revision


def test_fable_is_priced_and_the_default_checker():
    assert DEFAULT_CHECKER == "claude-fable-5-1"
    assert set(CHECKER_MODELS) == {"claude-fable-5-1", "gpt-5.6-sol", "gpt-6.2-astra"}        # OD-01 (1.0.3)
    assert bounded_price("claude-fable-5-1") == (10.0e-6, 50.0e-6)


def test_a_passed_check_signs_the_review_as_the_model_s_and_it_binds(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "experimental_library_dir", tmp_path / "private")
    catalog, r = fixture(tmp_path)
    service = checker(catalog)
    run = service.start(r.reference, "limit", 1.0)
    fake = FakeLLMClient([verdict()])
    outcome = service.run(run.session_id, llm_for=lambda model: fake)
    assert outcome.status == "approved" and outcome.revisions == [r.reference]
    review = load_review(outcome.review_id, catalog)
    assert review.checked_by_model == "claude-fable-5-1" and review.by_model and "not a person" in review.researcher
    assert current_review(r.reference, "limit", catalog).review_id == review.review_id
    sent = fake.calls[0]["messages"][0]["content"]
    assert "2507.00001" in sent and '"record"' in sent                # the literature search and the record were sent
    value = packet(r.reference, "limit", catalog=catalog)
    validation = validate(r.reference, "limit", .02, value["scientific_sha256"], catalog)
    bound = bind(r.reference, "limit", review.review_id, validation.validation_id, catalog)
    from adroit.evidence.runtime import _private_limit_evidence
    [source], _ = _private_limit_evidence([bound.reference])
    assert source.review == "verified" and source.reviewed_by_model == "claude-fable-5-1"
    from adroit.core.evidence import EvidenceContext
    context = EvidenceContext.model_construct(sources=[source])
    assert review_label("verified", [source.id], context) == ("verified: checked by Claude Fable 5.1, not by a "
                                                               "person")


def test_a_person_s_review_and_every_other_source_hash_as_before():
    review = SourceReview(review_id="x", signed_revision="r", result_id="limit", keys=[], scientific_sha256="0" * 64,
                          researcher="A. Person", reviewed_at="2026-11-18", checklist=[])
    assert "checked_by_model" not in review.model_dump() and "check_id" not in review.model_dump()
    assert "reviewed_by_model" not in SourceEvidence(id="s", reference="s").model_dump()
    assert review_label("verified", ["s"], None) == "verified"


def test_a_major_defect_is_re_read_by_the_assistant_and_checked_again(tmp_path):
    catalog, r, ref = drafted(tmp_path)
    service = checker(catalog)
    run = service.start(ref, "signal", 2.0)
    fake = FakeLLMClient([verdict(ok=False), answer(r.sources[0].sha256), verdict()])
    outcome = service.run(run.session_id, llm_for=lambda model: fake)
    assert outcome.status == "approved" and len(outcome.revisions) == 2 and len(outcome.checks) == 2
    reread = fake.calls[1]
    assert "the background count" in reread["messages"][0]["content"]              # the check's report, to the assistant
    scope_session = catalog.load(outcome.revisions[1]).provenance["extraction_session"]
    assert service.budgets.session(scope_session).model == "claude-opus-5-5"      # the assistant's own model
    assert load_review(outcome.review_id, catalog).signed_revision == outcome.revisions[1]


def test_no_agreement_after_two_re_readings_comes_back_to_the_researcher(tmp_path):
    catalog, r, ref = drafted(tmp_path)
    service = checker(catalog)
    run = service.start(ref, "signal", 2.0)
    sha = r.sources[0].sha256
    fake = FakeLLMClient([verdict(False), answer(sha), verdict(False), answer(sha), verdict(False)])
    outcome = service.run(run.session_id, llm_for=lambda model: fake)
    assert outcome.status == "needs_you" and len(outcome.checks) == 3 and len(outcome.revisions) == 3
    assert any("0.5 events" in m for m in outcome.mismatches) and not outcome.review_id
    assert current_review(outcome.final_revision, "signal", catalog) is None
    assert service.outcome(run.session_id) == outcome


def test_a_suggestion_is_applied_first_and_checked_once(tmp_path):
    catalog, r, ref = drafted(tmp_path)
    service = checker(catalog)
    run = service.start(ref, "signal", 2.0, retries=0, instruction="use the alternative background estimate")
    fake = FakeLLMClient([answer(r.sources[0].sha256), verdict(False)])
    outcome = service.run(run.session_id, llm_for=lambda model: fake)
    assert "use the alternative background estimate" in fake.calls[0]["messages"][0]["content"]
    assert outcome.status == "needs_you" and len(outcome.checks) == 1 and len(outcome.revisions) == 2


def test_only_a_confirmed_later_analysis_by_the_same_collaboration_rejects():
    superseded = NewerResult(arxiv_id="arXiv:2507.00001", title="Dark matter search results from the full exposure.",
                             year=2025, relation="superseded")
    invented = NewerResult(arxiv_id="2599.99999", title="A paper that does not exist", relation="superseded")
    misnamed = NewerResult(arxiv_id="2507.00001", title="Something else entirely", relation="superseded")
    stronger = NewerResult(arxiv_id="2507.00001", title=LATER.title, relation="stronger_elsewhere")
    lookup = lambda refs: {r.id: LATER for r in refs if r.id == LATER.id}          # noqa: E731
    found = confirmed(verdict(newer=[superseded, invented, misnamed, stronger]), lookup)
    assert [c.confirmed for c in found] == [True, False, False, True]
    major, notes = decide(verdict(), found)
    assert major == [f"superseded by a later analysis of the same collaboration: arXiv:2507.00001 ({LATER.title}, "
                     "2025)"]
    assert sum("unconfirmed citation, not used" in n for n in notes) == 2 and any("stronger" in n for n in notes)
    broken = confirmed(verdict(newer=[superseded]), lambda refs: (_ for _ in ()).throw(OSError("offline")))
    assert not broken[0].confirmed and "could not be asked" in broken[0].why
    assert decide(verdict(newer=[superseded]), broken)[0] == []                      # never a reason to reject


def test_an_unanswered_check_or_a_failed_question_fails():
    answer_ = verdict()
    answer_.checklist = answer_.checklist[1:]
    answer_.right_limit = CheckItem(name="right_limit", passed=False, reason="an expected sensitivity, not a limit")
    major, _ = decide(answer_, [])
    assert "source_values: not answered" in major and any("expected sensitivity" in m for m in major)
    assert same_title("Results from LZ's first run", "results from lz s first run")


def test_a_failed_or_changed_check_cannot_approve(tmp_path):
    catalog, r = fixture(tmp_path)
    service = checker(catalog)
    run = service.start(r.reference, "limit", 1.0)
    check = service.check(run, r.reference, 0, llm_for=lambda model: FakeLLMClient([verdict(False)]))
    assert not check.passed and service.load(check.check_id) == check
    with pytest.raises(ValueError, match="did not pass"):
        approve_by_model(check, catalog)
    with pytest.raises(ValueError, match="changed"):
        approve_by_model(check.model_copy(update={"passed": True, "scientific_sha256": "1" * 64}), catalog)


def test_a_check_needs_a_listed_model_a_budget_and_an_existing_result(tmp_path):
    catalog, r = fixture(tmp_path)
    service = checker(catalog)
    for kwargs in ({"model": "claude-opus-5-5"}, {"budget": 0.0}, {"result_id": "absent"}):
        args = {"reference": r.reference, "result_id": "limit", "budget": 1.0, **kwargs}
        with pytest.raises(ValueError):
            service.start(**args)


def test_the_literature_search_failing_is_said_and_the_check_goes_on(tmp_path):
    catalog, r = fixture(tmp_path)
    service = RecordChecker(catalog, search=lambda q, n: (_ for _ in ()).throw(OSError("offline")),
                            lookup=lambda refs: {})
    run = service.start(r.reference, "limit", 1.0)
    check = service.check(run, r.reference, 0, llm_for=lambda model: FakeLLMClient([verdict()]))
    assert check.passed and "offline" in check.search["error"]


def test_arxiv_s_search_answer_is_read_newest_first():
    atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2507.00001v2</id>'
            '<title>Dark matter search\n results</title><published>2025-07-01T00:00:00Z</published>'
            '<author><name>A. Author</name></author><summary>We report.</summary></entry></feed>')
    [paper] = parse_search(atom)
    assert (paper.id, paper.title, paper.year, paper.note) == ("2507.00001", "Dark matter search results", 2025,
                                                               "submitted 2025-07-01")


@pytest.mark.parametrize("first_passes", [False, True])
@pytest.mark.parametrize("name", list(CHECKS))
def test_a_check_answered_twice_fails_whatever_the_order(name, first_passes):
    """The post-review audit's PR-05: the last of two answers had been kept, so a failed check answered again as passed
    approved a wrong record. A repeat fails, in either order."""
    answer_ = verdict()
    again = CheckItem(name=name, passed=first_passes, reason="the second answer")
    first = next(c for c in answer_.checklist if c.name == name).model_copy(update={"passed": not first_passes})
    answer_.checklist = [c for c in answer_.checklist if c.name != name] + [first, again]
    major, _ = decide(answer_, [])
    assert f"{name}: answered 2 times; each check is answered once" in major


def test_an_unknown_check_name_fails_and_the_ordinary_set_passes():
    answer_ = verdict()
    assert decide(answer_, [])[0] == []
    answer_.checklist = [*answer_.checklist, CheckItem(name="looks_fine", passed=True, reason="")]
    assert "looks_fine: not one of the checks asked for" in decide(answer_, [])[0]


def _claim(field: str, text: str, rests_on: str = "2599.99999", location: str = "") -> RecordCheckAnswer:
    """``verdict()`` with one field failed for ``text``: declared as resting on the newer paper ``rests_on`` (empty: a
    failure of the record against its own source), at ``location``."""
    answer = verdict()
    if field == "defect":
        return answer.model_copy(update={"defects": [Defect(severity="major", what=text, rests_on=rests_on,
                                                            location=location)]})
    if field in ("right_limit", "imported_correctly"):
        return answer.model_copy(update={field: CheckItem(name=field, passed=False, reason=text, rests_on=rests_on,
                                                          location=location)})
    items = [c if c.name != field else CheckItem(name=c.name, passed=False, reason=text, rests_on=rests_on,
                                                 location=location) for c in answer.checklist]
    return answer.model_copy(update={"checklist": items})


FIELDS = ["defect", "right_limit", "imported_correctly", *CHECKS]          # the auditor's B2-01 to B2-09, one per branch


NEWER = NewerResult(arxiv_id="2599.99999", title="A later analysis of the full exposure", year=2026,
                    relation="superseded")
SUPERSEDABLE = ("defect", "right_limit", "dataset_overlap")


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("text", ["superseded by the full exposure", "a newer analysis replaces this result"])
def test_an_unconfirmed_newer_paper_declared_as_the_only_reason_never_rejects(field, text):
    """PR-10 (1.0.2): a failure whose only reason is a newer paper not confirmed as superseding is a note; a confirmed
    supersession rejects through newer_results. The claim is declared (``rests_on``), never inferred from the text, and
    honoured only where it is consistent (B34-04): on a failure a newer paper can be the reason for, naming the paper
    the answer lists as superseding this one. On a check of the record against its own source it rejects."""
    claim = _claim(field, text).model_copy(update={"newer_results": [NEWER]})
    major, notes = decide(claim, confirmed(claim, lambda refs: {}))
    if field in SUPERSEDABLE:
        assert major == [] and any(n.startswith("an unconfirmed claim of a newer analysis (arXiv:2599.99999)")
                                   for n in notes)
    else:
        assert major and text in major[0]
    found = confirmed(verdict(newer=[NewerResult(arxiv_id="2507.00001", title=LATER.title, year=2025,
                                                relation="superseded")]), lambda refs: {LATER.id: LATER})
    assert decide(_claim(field, text, rests_on="arXiv:2507.00001"), found)[0]       # confirmed: rejects


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("declared", ["2507.00001", "not-an-arxiv-id", "2599.99999"],
                         ids=["the_record_s_own_source", "not_an_identifier", "not_listed"])
def test_an_inconsistent_declaration_never_demotes_a_failure(field, declared):
    """The auditor's B34-04 (high): any nonempty ``rests_on`` that was not a confirmed supersession had demoted a failed check
    to a note, and the record could be approved and bound. The record's own source, a non-identifier, or a paper the
    answer does not list as superseding this one, leaves the failure a rejection, in every branch."""
    text = "the background is 0.5 events in the source; the record imports 0.4"
    claim = _claim(field, text, rests_on=declared)
    if declared == "2507.00001":                          # listed, but it is the record's own source
        claim = claim.model_copy(update={"newer_results": [NEWER.model_copy(update={"arxiv_id": "2507.00001"})]})
    major, _ = decide(claim, confirmed(claim, lambda refs: {}), own={"2507.00001"})
    assert major and text in major[0], (field, declared)


ORIGINAL = "arXiv:2507.00001, p. 1"         # the record's own source, by its identifier


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("newer", [(), (NewerResult(arxiv_id="2599.99999", title="An unrelated later paper", year=2026,
                                                     relation="related"),)], ids=["alone", "beside_a_newer_paper"])
def test_a_genuine_failure_citing_the_original_source_still_rejects(field, newer):
    """The auditor's B2-01 to B2-09 (severe): with PR-10's first repair, any identifier in a failure's text, the record's own
    source cited in its location among them, had made a genuine transcription failure a note, and the record was
    approved. The same mismatch, located by the source's identifier, beside an unrelated unconfirmed newer paper or
    not, rejects in every branch."""
    text = "the background is 0.5 events in the source; the record imports 0.4"
    for location in ("source, p. 1", ORIGINAL):
        claim = _claim(field, text, rests_on="", location=location).model_copy(update={"newer_results": list(newer)})
        citations = confirmed(claim, lambda refs: {})
        major, notes = decide(claim, citations)
        assert major and text in major[0] and location in major[0], (location, major, notes)
        assert not any(text in n for n in notes)


def test_a_defect_with_a_source_mismatch_rejects_whatever_it_declares_it_rests_on():
    """B2-01: a mixed statement keeps its transcription defect: record and source values that differ reject even where
    the defect also names a newer paper as its reason."""
    mixed = verdict().model_copy(update={"defects": [Defect(
        severity="major", what="the background", record_says="0.4 events", source_says="0.5 events",
        location=ORIGINAL, rests_on="2599.99999")]})
    assert decide(mixed, [])[0] == ["the background: the record says 0.4 events; the source says 0.5 events "
                                    f"({ORIGINAL})"]


def test_a_check_citing_the_original_source_goes_through_its_repair_rounds_and_never_approves(tmp_path):
    """B2-01's end-to-end control: the checker reports the record's miscopied background, citing the source by its
    identifier, at every check; the record assistant re-reads it twice (the normal repair rounds); the outcome comes
    back to the researcher with the mismatch kept, and no review is signed, so nothing can be bound."""
    catalog, r, ref = drafted(tmp_path)
    service = checker(catalog)
    run = service.start(ref, "signal", 2.0)
    sha = r.sources[0].sha256

    def cited() -> RecordCheckAnswer:
        failed = verdict(ok=False)
        return failed.model_copy(update={"defects": [d.model_copy(update={"location": ORIGINAL})
                                                     for d in failed.defects]})
    fake = FakeLLMClient([cited(), answer(sha), cited(), answer(sha), cited()])
    outcome = service.run(run.session_id, llm_for=lambda model: fake)
    assert outcome.status == "needs_you" and len(outcome.checks) == 3 and len(outcome.revisions) == 3
    assert any("0.5 events" in m and ORIGINAL in m for m in outcome.mismatches) and not outcome.review_id
    assert current_review(outcome.final_revision, "signal", catalog) is None


@pytest.mark.parametrize("field", SUPERSEDABLE)
@pytest.mark.parametrize("own, declared", [("2507.00001", "2507.00001v2"), ("2507.00001", "arXiv:2507.00001V3"),
                                           ("2507.00001", "2507.00001")],
                         ids=["a_version", "a_prefix_and_version", "unversioned"])
def test_the_record_s_own_source_in_any_version_never_excuses_a_failure(field, own, declared):
    """The auditor's B34R-01 (high): the record's own references are read without a version and the declaration kept it, so
    2507.00001v2 passed as another paper and a miscopied record was approved and bound. Compared by one identity
    (``paper``), the own source in any spelling leaves the failure a rejection, on each branch a newer paper can
    excuse; a different paper, versioned, is still a note."""
    from adroit.orchestrator.record_check import paper
    text = "the background is 0.5 events in the source; the record imports 0.4"
    listed = NEWER.model_copy(update={"arxiv_id": declared})
    claim = _claim(field, text, rests_on=declared).model_copy(update={"newer_results": [listed]})
    major, _ = decide(claim, confirmed(claim, lambda refs: {}), own={own})
    assert major and text in major[0] and paper(declared) == own
    other = _claim(field, text, rests_on="2599.99999v2").model_copy(
        update={"newer_results": [NEWER.model_copy(update={"arxiv_id": "arXiv:2599.99999v2"})]})
    assert decide(other, confirmed(other, lambda refs: {}), own={own})[0] == []


MISCOPIED = "the density is 0.3 GeV/cm³ in the source; the record imports 0.4"


def _run(tmp_path, monkeypatch, claim, own_reference: str | None = None, lookup=None):
    """The real check and signing of the fixture's limit on one answer, the record's own reference text replaced where
    given (its real extraction kept), and, where it is approved, its validation and binding (the auditor's B34R3 note: the
    helper had said it bound and had not); (outcome, catalog, revision, bound or None)."""
    from adroit.orchestrator import record_check
    monkeypatch.setattr(get_settings(), "experimental_library_dir", tmp_path / "private")
    catalog, r = fixture(tmp_path)
    if own_reference is not None:
        real = record_check.own_identifiers
        monkeypatch.setattr(record_check, "own_identifiers", lambda rev: real(rev.model_copy(update={
            "dossier": rev.dossier.model_copy(update={"references": [own_reference]})})))
    service = RecordChecker(catalog, search=lambda q, n: [], lookup=lookup or (lambda refs: {}))
    run = service.start(r.reference, "limit", 1.0, retries=0)
    outcome = service.run(run.session_id, llm_for=lambda model: FakeLLMClient([claim]))
    bound = None
    if outcome.status == "approved":
        value = packet(r.reference, "limit", catalog=catalog)
        validation = validate(r.reference, "limit", .02, value["scientific_sha256"], catalog)
        bound = bind(r.reference, "limit", outcome.review_id, validation.validation_id, catalog)
    return outcome, catalog, r.reference, bound


@pytest.mark.parametrize("field", SUPERSEDABLE)
@pytest.mark.parametrize("own, declared, listed", [("2507.00001V2", "2507.00001v3", "2507.00001"),
                                                   ("HEP-PH/9901234v2", "hep-ph/9901234v3", "hep-ph/9901234"),
                                                   ("physics/0605261v2", "physics/0605261v3", "physics/0605261")],
                         ids=["an_uppercase_version", "an_uppercase_archive", "another_archive"])
def test_the_own_source_in_a_spelling_the_parser_misses_is_never_signed_or_bound(tmp_path, monkeypatch, field, own,
                                                                                 declared, listed):
    """The auditor's B34R2-01 (high): the reference parser missed these spellings of the record's own source, its own set was
    empty, and a declaration naming that source excused a failed check: the miscopied record was signed and bound (nine
    cases). Read with the declarations' grammar, whatever the case, the failure comes back to the researcher, unsigned."""
    claim = _claim(field, MISCOPIED, rests_on=declared).model_copy(update={"newer_results": [
        NEWER.model_copy(update={"arxiv_id": listed})]})
    outcome, catalog, reference, bound = _run(tmp_path, monkeypatch, claim, own_reference=f"the source, arXiv:{own}")
    assert outcome.status == "needs_you" and not outcome.review_id and bound is None
    assert current_review(reference, "limit", catalog) is None


def test_a_different_versioned_paper_unconfirmed_is_still_a_note_and_signed(tmp_path, monkeypatch):
    """The positive control, through signing: a different paper, versioned and unconfirmed, is a note."""
    claim = _claim("right_limit", "a later analysis replaces this", rests_on="2599.99999V2").model_copy(
        update={"newer_results": [NEWER.model_copy(update={"arxiv_id": "arXiv: 2599.99999v2"})]})
    outcome, catalog, reference, bound = _run(tmp_path, monkeypatch, claim, own_reference="the source, arXiv:2507.00001V2")
    assert outcome.status == "approved" and current_review(reference, "limit", catalog) is not None
    assert bound is not None and bound.reference


def _atom(entry_id: str = "", title: str = "", year: int = 2025) -> str:
    entry = (f"<entry><id>{entry_id}</id><title>{title}</title><published>{year}-01-01T00:00:00Z</published>"
             "<author><name>A. Author</name></author><summary>s</summary></entry>") if entry_id else ""
    return f'<feed xmlns="http://www.w3.org/2005/Atom">{entry}</feed>'


@pytest.mark.parametrize("listed", ["arXiv: 2508.00001v2", "2508.00001V2", "ARXIV:2508.00001"])
@pytest.mark.parametrize("response, rejects", [
    (_atom("http://arxiv.org/abs/2508.00001v3", "Dark matter search results from the full exposure"), True),
    (_atom(), False),
    (_atom("http://arxiv.org/abs/2508.00001v3", "An unrelated paper on neutrino oscillations"), False),
    (_atom("http://arxiv.org/abs/2508.00001v3", "Dark matter search results from the full exposure", 2019), False)],
    ids=["found_and_matching", "missing", "another_title", "another_year"])
def test_a_listed_supersession_is_looked_up_as_arxiv_spells_it(tmp_path, monkeypatch, listed, response, rejects):
    """The auditor's B34R2-02 (medium): "arXiv: 2508.00001v2" and "2508.00001V2" were requested as written, the returned
    paper was not matched, and a confirmed supersession was reported as "arXiv has no such identifier" and approved.
    Requested and joined as arXiv spells it (the real lookup and Atom parsing, only the transport faked), a matching
    paper is confirmed and rejects; a missing one, another title or another year stays unconfirmed, a note."""
    import requests
    from adroit.retrieval.references import arxiv_lookup
    asked = []

    class Response:
        text = response

        def raise_for_status(self):
            return None
    monkeypatch.setattr(requests, "get", lambda url, params=None, **k: asked.append(params["id_list"]) or Response())
    claim = _claim("right_limit", "a later analysis replaces this", rests_on="2508.00001v3").model_copy(update={
        "newer_results": [NewerResult(arxiv_id=listed, title="Dark matter search results from the full exposure",
                                      year=2025, relation="superseded")]})
    outcome, catalog, reference, bound = _run(tmp_path, monkeypatch, claim, lookup=arxiv_lookup)
    assert asked and " " not in asked[0] and asked[0] == asked[0].lower()
    assert (outcome.status == "needs_you") is rejects
    assert (current_review(reference, "limit", catalog) is None) is rejects


@pytest.mark.parametrize("field", SUPERSEDABLE)
@pytest.mark.parametrize("own, declared, listed", [
    ("https://arxiv.org/pdf/math%2EGT/0309136v2.pdf", "math.GT/0309136v3", "math.GT/0309136"),
    ("https://arxiv.org/abs/physics%2F0605261v2", "physics/0605261v3", "physics/0605261"),
    ("https://arxiv.org/abs/physics%252F0605261v2", "PHYSICS/0605261", "physics/0605261v1")],
    ids=["encoded_subject_class", "encoded_slash", "encoded_twice"])
def test_the_own_source_behind_an_encoded_link_is_never_signed_or_bound(tmp_path, monkeypatch, field, own, declared,
                                                                        listed):
    """The auditor's B34R3-01 (high): an old-style source in a percent-encoded link was recognised by neither route, and a
    declaration naming it excused a failed check: six miscopied records signed and bound. Decoded first, it is the
    record's own source: the failure comes back to the researcher, unsigned and unbound."""
    claim = _claim(field, MISCOPIED, rests_on=declared).model_copy(update={"newer_results": [
        NEWER.model_copy(update={"arxiv_id": listed})]})
    outcome, catalog, reference, bound = _run(tmp_path, monkeypatch, claim, own_reference=f"the source: {own}")
    assert outcome.status == "needs_you" and bound is None and current_review(reference, "limit", catalog) is None


SUBJECT = "Dark matter search results from the full exposure"


@pytest.mark.parametrize("field", SUPERSEDABLE)
@pytest.mark.parametrize("listed", ["math.GT/0309136v3", "MATH.gt/0309136",
                                    "<https://export.arxiv.org/pdf/math.GT/0309136v3.pdf>"])
@pytest.mark.parametrize("response, rejects", [
    (_atom("http://arxiv.org/abs/math.GT/0309136v3", SUBJECT), True),
    (_atom(), False),
    (_atom("http://arxiv.org/abs/math.GT/0309136v3", "An unrelated paper on knots"), False),
    (_atom("http://arxiv.org/abs/math.GT/0309136v3", SUBJECT, 2019), False)],
    ids=["found_and_matching", "missing", "another_title", "another_year"])
def test_a_subject_class_paper_is_requested_as_arxiv_spells_it_and_confirmed(tmp_path, monkeypatch, field, listed,
                                                                              response, rejects):
    """The auditor's B34R3-02 (medium): math.GT was lowered to math.gt, and arXiv's answer, compared case-sensitively, was not
    matched: a confirmed supersession was approved and bound. Requested with arXiv's own spelling and matched by
    identity, a matching paper is confirmed and rejects; missing, another title or another year stays a note."""
    import requests
    from adroit.retrieval.references import arxiv_lookup
    asked = []

    class Response:
        text = response

        def raise_for_status(self):
            return None
    monkeypatch.setattr(requests, "get", lambda url, params=None, **k: asked.append(params["id_list"]) or Response())
    claim = _claim(field, "a later analysis replaces this", rests_on="math.GT/0309136v3").model_copy(update={
        "newer_results": [NewerResult(arxiv_id=listed, title=SUBJECT, year=2025, relation="superseded")]})
    outcome, catalog, reference, bound = _run(tmp_path, monkeypatch, claim, lookup=arxiv_lookup)
    assert asked and asked[0].startswith("math.GT/0309136")
    assert (outcome.status == "needs_you") is rejects and (bound is None) is rejects
