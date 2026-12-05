from nicegui.testing import User
from adroit.ui.app import build_pages
from tests.orchestrator.test_reanalysis import parent
from tests.ui.test_model_library import capture

async def test_reopen_review_fresh_run_and_stale_editor_gate(user:User,tmp_path,monkeypatch):
    root=tmp_path/'runs'
    root.mkdir()
    path=parent(root)
    calls=capture(monkeypatch)
    build_pages(root)
    await user.open('/reanalyse')
    user.find('Saved study/result').elements.pop().value=str(path)
    user.find('Reopen saved inputs').click()
    await user.should_see('Immutable draft:')
    user.find('Run fresh reviewed child analysis').click()
    assert not calls
    user.find('Save changes / review this draft').click()
    user.find('Analysis reviewer name').elements.pop().value='Fixture'
    user.find('I reviewed the exact model').click()
    user.find('Run fresh reviewed child analysis').click()
    await user.should_see('Run: Reanalysis track1')
    assert calls[0][:2]==['reanalyse','run'] and '--expected-hash' in calls[0] and '--confirmed' in calls[0]
    assert '--budget' not in calls[0]


async def test_the_start_is_the_page_s_primary_button_named_for_what_it_does(user:User,tmp_path,monkeypatch):
    """OT-02 (1.0.2): the start had been hard to find. The reopen button is the page's primary action, under the
    choices, named for what it does and disabled with its reason until something is chosen; the draft's run button is
    primary and named for its run."""
    from nicegui import ui
    root=tmp_path/'runs'
    root.mkdir()
    path=parent(root)
    capture(monkeypatch)
    build_pages(root)
    await user.open('/reanalyse')
    button=next(iter(user.find(marker='reopen_primary').elements))
    assert not button.enabled and button.props.get('color')=='primary'
    await user.should_see('Choose a saved study or model above')
    user.find('Saved study/result').elements.pop().value=str(path)
    next(e for e in user.find(kind=ui.select).elements if e.props.get('label')=='Run it as').value='track1'
    assert button.enabled and button.text=='Reopen saved inputs to constrain this model'
    user.find(marker='reopen_primary').click()
    await user.should_see('Immutable draft:')
    run=next(iter(user.find(marker='run_primary').elements))
    assert run.text=='Run fresh reviewed child analysis: Constrain this model' and run.props.get('color')=='primary'
