"""Real-browser journeys for the signal-qualified plane, the central direct-detection exclusion and the workbench's
small signs (1.0.2: SD-01 and OB-08, the owner's plan of 2026-11-24; ``scripts/browser_acceptance.py`` runs them).

- ``signal_plane``: two saved Explain a signal studies, one whose plane holds a joint thermal explanation and one whose
  thermal solution meets the weak signal criterion but lies outside the fit's 68% interval at its mass (OT-17), each
  opened from Studies, its plane's conclusion read on the study page and its thermal point on the point page, before
  and after the server restarts.
- ``central_exclusion``: a saved Track 1 study whose thermal root is excluded at the halo region's centre, its
  robustness incomplete (the vector study's 88.59 GeV point): its own status in the drawn point table, its point page,
  and the exported ``points.csv``, before and after a restart.
- ``signs``: the menu's count of what needs attention (a failed run counted, then cleared by opening Activity) and the
  "Loading…" sign after a click on a study's link, none after a click with a modifier key.

Their saved studies are written by the real writers (``runs._write``, ``studies.record``) from the test fixtures named
below; no scan or fit runs (``SUBSTITUTED``). Each journey has a mutation control (``CONTROLS``), its defect in
``scripts/netguard/acceptance_mutations.py``.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

from browser_harness import Workbench, helper

SEED = """
import sys
sys.path.insert(0, 'scripts')
import browser_signal
browser_signal.seed()
"""

SUBSTITUTED = {
    "signal-plane studies": "the two Explain a signal studies and the central-exclusion study are written by the real "
                            "writers from the test fixtures (tests/orchestrator/test_signal_plane.py's crossing and "
                            "certificate, tests/evidence/test_points.py's plane, tests/fixtures/vector_dd_pending's "
                            "88.59 GeV root); no scan or fit runs for them",
}
DESCRIBES = {"signal-plane studies": ("signal_plane", "central_exclusion")}

CDMS = "CDMS II Si (2013)"
EXPLAINED, NOT_EXPLAINED, CENTRAL_STUDY = "signal_explained", "signal_not_explained", "vector_central"
JOINT_YES = "1 is a joint thermal explanation"
JOINT_NO = "no joint thermal explanation was resolved there"
OUTSIDE = "0 of 1 lie inside the fit's 68% interval at their mass"


# --- the saved studies (run in the workbench's environment by ``helper``) ------------------------------------------

def seed() -> None:
    """Write the journeys' studies into the workbench's runs folder."""
    from adroit.core.config import get_settings
    root = get_settings().runs_dir
    _central(root)
    _signal(root, True)
    _signal(root, False)
    failed = root / "a_failed_run"
    failed.mkdir(parents=True)
    from datetime import datetime, timedelta

    from adroit.ui import engine
    # ended an hour ago: the menu counts a failure of the last week only (``recovery.RECENT``). A fixed date here
    # (2026-11-29) passed 1.0.2's checks on 2026-12-05 and failed 1.0.3's on 2026-12-11 (RC-08)
    ended = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
    engine.save(engine.Job(title="a failed run", kind="track1", command=["track1", "missing.yaml"], folder=str(failed),
                           status="failed", returncode=1, finished=ended))


def _central(root: Path) -> None:
    """The headless page test's study (``tests/ui/test_signal_dd_pages._study``), in this runs folder."""
    import gzip
    import json
    from adroit.orchestrator import studies
    from adroit.orchestrator.track1 import Track1Result
    from adroit.parameter_space.verdict import Crossing
    from tests.evidence.test_points import _result
    folder = root / CENTRAL_STUDY
    folder.mkdir(parents=True)
    path = _result(folder)
    fixtures = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
    saved = next(c for c in json.load(gzip.open(fixtures / "vector_dd_pending.json.gz"))["pending_crossings"]
                 if abs(c["point"]["m_chi"] - 88.59) < 0.01)
    result = Track1Result.model_validate_json(path.read_text())
    crossing = Crossing.model_validate(saved | {"kind": "contour", "converged": True})
    result = result.model_copy(update={"verdict": result.verdict.model_copy(update={"crossings": [crossing]}),
                                       "fixed": result.scan.request.fixed})
    from adroit.orchestrator import runs, track1
    runs._write(folder, result, track1.report(result), "track1", "a vector, central exclusion")
    studies.record(folder, "track1", "a vector, central exclusion")


def _signal(root: Path, explained: bool) -> None:
    """An Explain a signal study whose plane's one thermal solution (10 GeV, g_χ = 0.37, thermal checks satisfied,
    allowed by its constraints at the same fixed benchmark) meets the signal criterion inside (``explained``) or outside
    the fit's 68% interval at its mass."""
    from adroit.orchestrator import runs, single_idea, studies
    from adroit.orchestrator.track1 import Track1Result
    from adroit.parameter_space import assessment as A
    from adroit.parameter_space import simplified
    from adroit.parameter_space.classes import Point
    from adroit.parameter_space.scan import PointResult
    from adroit.parameter_space.verdict import Crossing
    from tests.evidence.test_points import _result
    from tests.orchestrator.test_signal_plane import _certificate
    folder = root / (EXPLAINED if explained else NOT_EXPLAINED)
    folder.mkdir(parents=True)
    t1 = Track1Result.model_validate_json(_result(folder).read_text())
    p = Point(m_chi=10.0, m_med=1000.0, g_chi=0.37 if explained else 0.7, g_q=0.25)
    evaluation = PointResult(point=p, omega_h2=0.12, dd_kind="none", dd_sigma_cm2=0.0, dd_limit_cm2=None,
                             excluded={"gamma rays (Fermi-LAT dwarfs)": False})
    crossing = Crossing(point=p, status="viable", kind="contour", converged=True, halo="", nominal_status="viable",
                        certificate=_certificate("viable"), evaluation=evaluation, omega_h2=0.12, target=0.12)
    t1 = t1.model_copy(update={"verdict": t1.verdict.model_copy(update={"crossings": [crossing], "level": "viable"}),
                               "fixed": t1.scan.request.fixed})
    where = "the fixed benchmark SHM"
    signal = A.judge_signal(-10.0, -14.6 if explained else -12.7, 3.0, experiment=CDMS, halo=where).model_copy(
        update={"interval": "inside" if explained else "outside", "interval_regions": [(0.30, 0.56)]})
    assessed = A.from_crossing(crossing, signal)
    plane = A.SignalPlane(experiment=CDMS, halo=where, constraints_halo=where, same_halo=True,
                          joint_criterion=A.JOINT_CRITERION, null_log_l=-14.6, crossings=[assessed],
                          joint=[A.joint(assessed, True)[0]])
    request = single_idea.SingleIdeaRequest(experiment=CDMS, spec=simplified.model("vector", 10, 1000),
                                            masses_gev=[10.0], null_modules=[], literature=False, workers=1)
    band = [single_idea.BandPoint(m_chi=10.0, s_hat=3.0, events_at_unit=3.0, mu_hat=1.0, mu_68=(0.5, 1.5),
                                  z_local=3.0, point=p.model_copy(update={"g_chi": 0.43}), fitted_value=0.43,
                                  fitted_68=(0.30, 0.56), m_med=1000.0, status="viable")]
    level, summary = single_idea._with_plane("undetermined", "the band's thermal points are not resolved", plane)
    result = single_idea.SingleIdeaResult(request=request, verified=True, band=band, best="vector@10", global_z=2.5,
                                          global_method="toys", track1=t1, signal_plane=plane, level=level,
                                          summary=summary)
    title = "a signal, explained on its plane" if explained else "a signal, not explained on its plane"
    runs._write(folder, result, single_idea.report(result), "single_idea", title)
    studies.record(folder, "single_idea", title)


# --- the journeys ----------------------------------------------------------------------------------------------------

def _open_study(page, bench: Workbench, title: str) -> str:
    page.goto(bench.url + "/studies")
    page.wait_text(title)
    page.click_text(title, "a")
    page.wait(lambda: "/study" in page.url(), "the study page")
    page.ready()
    page.wait_text(title)
    return page.text()


def journey_signal_plane(browser, root: Path) -> list[str]:
    """SD-01: Explain a signal's plane, a positive and a negative case, in the browser, before and after a restart."""
    bench = Workbench(root / "signal_plane", warm=("/studies",))
    helper(SEED, bench.env)
    bench.start()
    seen = []
    try:
        page = browser.page()
        for attempt in ("before", "after"):
            text = _open_study(page, bench, "a signal, explained on its plane")
            assert JOINT_YES in text, f"the explained study's plane holds a joint thermal explanation: {text[:1500]}"
            assert "A VIABLE THERMAL EXPLANATION" in text, "its headline reads viable, from its plane's joint explanation"
            text = _open_study(page, bench, "a signal, not explained on its plane")
            assert JOINT_NO in text, f"the other's plane resolves no joint explanation: {text[:1500]}"
            assert OUTSIDE in text, "its thermal solution is read outside the fit's 68% interval (OT-17)"
            seen.append(f"{attempt} a restart: the joint explanation on one plane, none on the other, each said why")
            if attempt == "before":
                page.goto("about:blank", ready=False)
                bench.restart()
    finally:
        bench.stop()
    return seen


def journey_central_exclusion(browser, root: Path) -> list[str]:
    """SD-01: a Track 1 study's central exclusion on its study page, its point page and its exported points.csv,
    before and after a restart."""
    from browser_acceptance import point_table
    bench = Workbench(root / "central", warm=("/studies",))
    helper(SEED, bench.env)
    bench.start()
    downloads = root / "central" / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    seen = []
    try:
        page = browser.page()
        try:
            page.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(downloads))
        except RuntimeError:
            page.call("Page.setDownloadBehavior", behavior="allow", downloadPath=str(downloads))
        for attempt in ("before", "after"):
            _open_study(page, bench, "a vector, central exclusion")
            table = point_table(page)
            row = page.evaluate(ROOT_ROW)
            assert "excluded at the central SHM" in row, f"the root is listed with its own status: {row!r}"
            page.evaluate(ROOT_EXPLAIN)                                 # the thermal root's own row
            page.wait(lambda: "/study/point" in page.url() and "contour" in page.url(), "the root's point page")
            page.ready()
            page.wait_text("excluded at the central SHM")
            point = page.text()
            assert "halo coverage incomplete" in point, "the point page qualifies the central exclusion"
            assert "excluded throughout" not in point, "never called robust"
            if attempt == "before":
                import zipfile
                _open_study(page, bench, "a vector, central exclusion")
                page.click_text("Download")
                page.click_text("Numerical tables (CSV, JSON, column guide)", ".q-menu .q-item")
                found = page.wait(lambda: next(iter(downloads.glob("*.zip")), None), "the browser to save the tables",
                                  180)
                with zipfile.ZipFile(found) as archive:
                    name = next(n for n in archive.namelist() if n.endswith("points.csv"))
                    rows = list(csv.DictReader(io.StringIO(archive.read(name).decode())))
                root_rows = [r for r in rows if r["point"].startswith("contour")]
                assert root_rows and all(r["status"] == "excluded at the central SHM" for r in root_rows), \
                    f"the exported points.csv lists the root with its own status: {root_rows[:2]}"
                seen.append(f"points.csv saved by the browser: {len(rows)} rows, the root among them")
            seen.append(f"{attempt} a restart: {table}; its own status, and its point page qualified")
            if attempt == "before":
                page.goto("about:blank", ready=False)
                bench.restart()
    finally:
        bench.stop()
    return seen


# the drawn point table's row of the thermal root, as a person reads it (the status filter also names the status)
ROOT_ROW = """(() => { const row = [...document.querySelectorAll('tbody tr')].find(r =>
    r.innerText.includes('contour:0')); return row ? row.innerText : ''; })()"""
# the drawn point table's row of the thermal root, its "explain" link followed
ROOT_EXPLAIN = """(() => { const row = [...document.querySelectorAll('tbody tr')].find(r =>
    r.innerText.includes('contour:0')); const a = row && row.querySelector('a'); if (a) { a.click(); } return !!a; })()"""
# a click on the study's link, kept on this page by the window (after the page's own listener has seen it)
CLICK = """(() => {{ window.addEventListener('click', e => e.preventDefault(), {{once: true}});
    const a = [...document.querySelectorAll('a')].find(a => a.innerText.trim() === 'a vector, central exclusion');
    a.dispatchEvent(new MouseEvent('click', {{bubbles: true, cancelable: true, metaKey: {meta}}})); return true; }})()"""
LOADING_SIGN = "(() => { const s = document.getElementById('adroit-loading'); " \
               "return s && s.style.display === 'block' ? s.innerText : ''; })()"


def journey_signs(browser, root: Path) -> list[str]:
    """OB-08: the menu's count of what needs attention, and the "Loading…" sign after a click on a study's link."""
    bench = Workbench(root / "signs", warm=("/studies",))
    helper(SEED, bench.env)
    bench.start()
    seen = []
    try:
        page = browser.page()
        page.goto(bench.url + "/studies")
        page.wait_text("a vector, central exclusion")
        assert "need attention" in page.text(), "the menu counts the failed run as needing attention"
        seen.append("the menu counts the failed run")
        assert not page.evaluate(LOADING_SIGN), "no sign before a click"
        page.evaluate(CLICK.format(meta="true"))
        assert not page.evaluate(LOADING_SIGN), "no sign after a click with a modifier key"
        page.evaluate(CLICK.format(meta="false"))
        shown = page.evaluate(LOADING_SIGN)
        assert shown == "Loading…", f"the sign reads 'Loading…' after a click on the study's link: {shown!r}"
        seen.append("the sign reads 'Loading…' after a click on a study's link; none with a modifier key")
        page.goto(bench.url + "/activity")
        page.wait_text("Needs attention")
        page.goto(bench.url + "/studies")
        page.wait_text("a vector, central exclusion")
        assert "need attention" not in page.text(), "opening Activity records what it showed: no count afterwards"
        seen.append("opening Activity cleared the menu's count")
    finally:
        bench.stop()
    return seen


JOURNEYS = {"signal_plane": journey_signal_plane, "central_exclusion": journey_central_exclusion,
            "signs": journey_signs}
# (journey, the defect its children restore, the invariant its failure must name)
CONTROLS = [("signal_plane", "joint_ignores_interval", "resolves no joint explanation"),
            ("signal_plane", "signal_plane_withheld", "headline reads viable"),
            ("central_exclusion", "central_exclusion_dropped", "its own status"),
            ("signs", "menu_counts_seen", "no count afterwards"),
            ("signs", "loading_sign_removed", "reads 'Loading…'")]
