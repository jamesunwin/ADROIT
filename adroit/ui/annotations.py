"""Study organisation in the workbench (``orchestrator.annotations``; the owner's workbench plan of 2026-10-18, part 2
§G): filters on the studies page and an annotation card on each study. Annotations are kept apart from the studies."""
from __future__ import annotations

from pathlib import Path

from nicegui import ui

FILTERS = (('project', 'project'), ('tag', 'tag'), ('model', 'model revision'), ('dataset', 'dataset or profile'),
           ('verdict', 'verdict'), ('certification', 'certification'), ('status', 'status'))


def filter_bar(rows, on_change) -> dict:
    """The filter controls; returns their live values (read them in ``on_change``)."""
    from adroit.orchestrator.annotations import choices
    options = choices(rows)
    controls: dict = {}
    with ui.row().classes('items-end gap-2 flex-wrap').mark('study_filters'):
        controls['text'] = ui.input('Find a study', placeholder='a title, label, project, tag or note') \
            .classes('w-72').on_value_change(lambda _: on_change())
        for name, label in FILTERS:
            if options[name]:
                controls[name] = ui.select({'': f'any {label}', **{v: v for v in options[name]}}, value='',
                                           label=label).classes('w-56').mark(f'filter_{name}') \
                    .on_value_change(lambda _: on_change())
        controls['favourite'] = ui.checkbox('favourites only (mark one with its ☆)') \
            .on_value_change(lambda _: on_change())
    return controls


def values(controls: dict) -> dict:
    """The filters' current values for ``annotations.select``."""
    return {k: (c.value or ('' if k != 'favourite' else False)) for k, c in controls.items()}


def badges(annotation) -> None:
    """A study's project, tags and favourite, beside its title."""
    if annotation is None:                         # the favourite is its star (``star``, OB-13), beside the title
        return
    if annotation.project:
        ui.badge(annotation.project, color='teal').props('outline')
    for tag in annotation.tags:
        ui.badge(tag, color='grey-6').props('outline')


def star(root: Path, folder: Path, favourite: bool, on_change=None):
    """A study's favourite star, which marks or unmarks it at once (OB-13: it had been only a checkbox in a collapsed
    panel, saved with that panel), kept apart from the study like every annotation; ``on_change``: told the new value."""
    from adroit.orchestrator import annotations as an
    marked = {'on': bool(favourite)}

    def show() -> None:
        button.text = '★' if marked['on'] else '☆'
        button.tooltip('a favourite: listed by "favourites only" (press to unmark)' if marked['on'] else
                       'mark as a favourite')

    def toggle() -> None:
        marked['on'] = an.toggle_favourite(root, folder).favourite      # from the file as pressed (OS-08)
        show()
        if on_change is not None:
            on_change(marked['on'])

    def shown_as(on: bool) -> None:
        """Show a favourite saved elsewhere (the page's panel), writing nothing."""
        marked['on'] = bool(on)
        show()
    button = ui.button('', on_click=toggle).props('flat dense round').classes('text-amber-600 text-lg') \
        .mark('favourite_star', f'favourite_{Path(folder).name}')
    button.shown_as = shown_as
    show()
    return button


def annotation_card(root: Path, folder: Path, on_saved=None):
    """On a study page: its label, project, tags, favourite flag and note, saved apart from the study; each field the
    panel changed is saved, every other kept as it is then (``annotations.merge``); ``on_saved``: told the saved
    annotation (the page's star)."""
    from adroit.orchestrator import annotations as an
    current = an.load(root).get(an.key(root, folder)) or an.Annotation()
    opened = {'as': current}
    with ui.expansion('Label, project, tags and notes' + (f' ({current.project})' if current.project else ''),
                      value=bool(current.note)).classes('w-full').mark('annotation'):
        ui.label('Kept apart from the study: labelling or filing it changes neither its results nor its evidence.') \
            .classes('text-sm text-gray-600')
        with ui.row().classes('items-end gap-2'):
            label = ui.input('display label', value=current.label).classes('w-72').mark('annotation_label')
            project = ui.input('project', value=current.project,
                               placeholder='Paper A / vector mediator / final figures').classes('w-96') \
                .mark('annotation_project')
            favourite = ui.checkbox('favourite', value=current.favourite).mark('annotation_favourite')
        tags = ui.input('tags (comma-separated)', value=', '.join(current.tags)).classes('w-full') \
            .mark('annotation_tags')
        note = ui.textarea('note', value=current.note).classes('w-full').props('rows=3').mark('annotation_note')

        def shown(saved) -> None:
            """The panel showing ``saved``, every field, and taking it as what it shows: a field another window saved
            is shown, never written back as this panel's edit (the auditor's OT2-01: only the favourite had been refreshed,
            so a second Save restored the other window's older note)."""
            label.set_value(saved.label)
            project.set_value(saved.project)
            tags.set_value(', '.join(saved.tags))
            note.set_value(saved.note)
            favourite.set_value(saved.favourite)
            opened['as'] = saved

        def save() -> None:
            edited = an.Annotation(label=label.value or '', project=project.value or '',
                                   tags=[t.strip() for t in (tags.value or '').split(',') if t.strip()],
                                   favourite=bool(favourite.value), note=note.value or '')
            saved = an.merge(root, folder, opened['as'], edited)
            shown(saved)                     # every field as saved, the next Save's baseline (the auditor's OT2-01)
            if on_saved is not None:
                on_saved(saved)
            ui.notify('saved')
        ui.button('Save', on_click=save).props('outline').mark('save_annotation')

    def shown_as(on: bool) -> None:
        """Show a favourite the page's star saved, as the panel's own (its Save then keeps it)."""
        favourite.set_value(bool(on))
        opened['as'] = opened['as'].model_copy(update={'favourite': bool(on)})
    favourite.shown_as = shown_as
    return favourite
