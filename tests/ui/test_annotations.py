"""Study organisation in the workbench (the owner's workbench plan of 2026-10-18, part 2 §G)."""
from urllib.parse import urlencode

from nicegui.testing import User

from adroit.orchestrator import annotations as an
from adroit.ui.app import build_pages
from tests.orchestrator.test_annotations import _study


async def test_a_study_is_labelled_on_its_page_and_filtered_on_the_list(user: User, tmp_path):
    root = tmp_path / 'runs'
    a = _study(root, 'a', verdict='viable')
    _study(root, 'b', verdict='excluded')
    (root / 'a' / 'report.md').write_text('# A\n')
    build_pages(root)
    await user.open('/study?' + urlencode({'path': 'a'}))
    user.find(marker='annotation_label').elements.pop().value = 'the final scan'
    user.find(marker='annotation_project').elements.pop().value = 'Paper A / final figures'
    user.find(marker='annotation_tags').elements.pop().value = 'figure, final'
    user.find(marker='save_annotation').click()
    await user.should_see('saved')
    assert an.load(root)['a'].tags == ['figure', 'final']
    await user.open('/studies')
    await user.should_see('the final scan')
    user.find(marker='filter_project').elements.pop().value = 'Paper A'
    await user.should_see('the final scan')
    await user.should_not_see('study b')
    assert a.title == 'study a'


async def test_a_star_marks_a_favourite_from_its_row_and_its_page(user: User, tmp_path):
    """OB-13 (1.0.2): a favourite had been marked only inside the collapsed annotation panel, saved with it. A star on
    each row and beside the title marks or unmarks the study at once; the filter then lists it, and the panel's
    checkbox agrees; its other annotations are kept."""
    root = tmp_path / 'runs'
    _study(root, 'a', verdict='viable')
    _study(root, 'b', verdict='excluded')
    (root / 'a' / 'report.md').write_text('# A\n')
    an.save(root, root / 'a', an.Annotation(label='the final scan', tags=['figure']))
    build_pages(root)
    await user.open('/studies')
    await user.should_see('mark one with its ☆')
    user.find(marker='favourite_a').click()                          # marked from its row
    marked = an.load(root)['a']
    assert marked.favourite and marked.label == 'the final scan' and marked.tags == ['figure']
    assert user.find(marker='favourite_a').elements.pop().text == '★'
    user.find('favourites only (mark one with its ☆)').elements.pop().value = True
    await user.should_see('the final scan')
    await user.should_not_see('study b')
    await user.open('/study?' + urlencode({'path': 'a'}))
    assert user.find(marker='annotation_favourite').elements.pop().value is True
    user.find(marker='favourite_a').click()                          # unmarked from its page
    assert not an.load(root)['a'].favourite
    assert user.find(marker='annotation_favourite').elements.pop().value is False


async def test_the_panel_s_save_and_the_star_show_one_favourite(user: User, tmp_path):
    """The auditor's OS-08: the favourite ticked and saved in the panel had left the star at ☆, and pressing it then wrote the
    favourite again instead of unmarking it. Both show the saved state, each way, and a stale page's star and Save
    act on the study as it is when pressed."""
    root = tmp_path / 'runs'
    _study(root, 'a', verdict='viable')
    (root / 'a' / 'report.md').write_text('# A\n')
    build_pages(root)
    await user.open('/study?' + urlencode({'path': 'a'}))
    user.find(marker='annotation_favourite').elements.pop().value = True
    user.find(marker='save_annotation').click()                      # Save → star
    await user.should_see('saved')
    assert an.load(root)['a'].favourite and user.find(marker='favourite_a').elements.pop().text == '★'
    user.find(marker='favourite_a').click()                          # the star unmarks the saved favourite
    assert not (an.load(root).get('a') or an.Annotation()).favourite
    assert user.find(marker='annotation_favourite').elements.pop().value is False
    an.set_favourite(root, root / 'a', True)                         # marked from another window: this page is stale
    user.find(marker='annotation_label').elements.pop().value = 'the final scan'
    user.find(marker='save_annotation').click()                      # its Save keeps that favourite
    assert an.load(root)['a'].favourite and an.load(root)['a'].label == 'the final scan'
    an.set_favourite(root, root / 'a', False)                        # unmarked elsewhere: the star marks it
    user.find(marker='favourite_a').click()
    assert an.load(root)['a'].favourite and user.find(marker='favourite_a').elements.pop().text == '★'


async def test_a_stale_panel_saved_twice_keeps_what_another_window_saved(user: User, create_user, tmp_path):
    """The auditor's OT2-01: window B saved a field; window A saved another field twice. A's first Save had kept B's value,
    but A's panel still showed the old one, and its second Save wrote that back. Every field, and the favourite."""
    root = tmp_path / 'runs'
    _study(root, 'a', verdict='viable')
    (root / 'a' / 'report.md').write_text('# A\n')
    build_pages(root)
    fields = {'annotation_label': ('label', 'from B', 'from B'), 'annotation_project': ('project', 'B / P', 'B / P'),
              'annotation_tags': ('tags', 'b1, b2', ['b1', 'b2']), 'annotation_note': ('note', 'B note', 'B note')}
    other = create_user()
    for marker, (field, typed, stored) in fields.items():
        an.save(root, root / 'a', an.Annotation(label='start', note='start note'))
        await user.open('/study?' + urlencode({'path': 'a'}))           # A, opened first
        await other.open('/study?' + urlencode({'path': 'a'}))          # B
        other.find(marker=marker).elements.pop().value = typed
        other.find(marker='save_annotation').click()
        assert getattr(an.load(root)['a'], field) == stored
        unrelated = 'annotation_project' if marker != 'annotation_project' else 'annotation_label'
        for n, value in enumerate(('A one', 'A two')):
            user.find(marker=unrelated).elements.pop().value = value
            user.find(marker='save_annotation').click()
            assert getattr(an.load(root)['a'], field) == stored, (field, n)
        shown = user.find(marker=marker).elements.pop().value
        assert shown == typed, field                                   # A shows what is saved
