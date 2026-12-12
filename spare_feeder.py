"""Connect a drawn load to an unused outgoing protective device on a board."""
from collections import defaultdict
import tkinter as tk
from tkinter import ttk

from engineering import state_of
from engine import fmt, number
from equipment_types import LOAD_TYPES
from native_layout import place_dialog


LOADS = (*LOAD_TYPES, 'motor')


def spare_feeders(project, load_id):
    """Find undrawn outgoing circuits without a recorded existing load."""
    nodes = {obj['id']: obj for obj in project['nodes']}
    incoming, children = defaultdict(list), defaultdict(list)
    for edge in project['edges']:
        incoming[edge['target']].append(edge)
        children[edge['source']].append(edge['target'])
    if nodes.get(load_id, {}).get('kind') not in LOADS or incoming[load_id]:
        return []
    # A feed-through load may already supply other equipment. Connecting a
    # downstream spare upstream of the load would create a loop.
    downstream = set()
    todo = [load_id]
    while todo:
        current = todo.pop()
        if current not in downstream:
            downstream.add(current)
            todo.extend(children[current])
    found = []
    for obj in nodes.values():
        uid = obj['id']
        if obj['kind'] != 'breaker' or children[uid] or uid in downstream:
            continue
        data = obj['data']
        if data.get('existing_a') not in (None, '') and number(data, 'existing_a', zero=True) != 0:
            continue
        current = uid
        seen = set()
        while current not in seen and len(incoming[current]) == 1:
            seen.add(current)
            feed = incoming[current][0]
            if feed['data'].get('kind') != 'wire':
                break
            parent = nodes.get(feed['source'])
            if parent is None:
                break
            if parent['kind'] == 'board':
                found.append((parent, obj))
                break
            if parent['kind'] not in ('junction', 'junction_box', 'switch', 'contactor'):
                break
            current = parent['id']
    return found


def choose_spare(app):
    if not app.inspector.flush():
        return
    obj = app.item()
    if not obj or obj.get('kind') not in LOADS:
        app.note('Marker lasten du vil koble til en ledig avgang.')
        return
    if app.is_reader():
        app.note('Reserver prosjektet for redigering for å koble til lasten.')
        return
    load_id = obj['id']
    if any(e['target'] == load_id for e in app.project['edges']):
        app.note('Lasten har en innkommende forbindelse. Åpne kursen for å se matingen.')
        return
    choices = spare_feeders(app.project, load_id)
    win = tk.Toplevel(app.root)
    win.transient(app.root)
    win.title('Koble last til ledig avgang')
    place_dialog(win, app.root, (650, 405))
    frame = ttk.Frame(win, padding=12)
    frame.pack(fill='both', expand=True)
    ttk.Label(frame, text=obj['name'], font=('TkDefaultFont', 12, 'bold')).pack(anchor='w')
    search = ttk.Frame(frame)
    search.pack(fill='x', pady=(8, 4))
    ttk.Label(search, text='Søk etter tavle eller vern').pack(side='left', padx=(0, 8))
    query = tk.StringVar()
    ttk.Entry(search, textvariable=query).pack(side='left', fill='x', expand=True)
    listing = ttk.Frame(frame)
    listing.pack(fill='both', expand=True)
    cols = ('Tavle', 'Vern', 'Karakteristikk', 'In [A]', 'Poler', 'Stilling')
    view = ttk.Treeview(listing, show='headings', selectmode='browse', columns=cols, height=6)
    scrollbar = ttk.Scrollbar(listing, orient='vertical', command=view.yview)
    view.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side='right', fill='y')
    view.pack(fill='both', expand=True)
    for col, width in zip(cols, (150, 160, 95, 55, 50, 75)):
        view.heading(col, text=col)
        view.column(col, width=width, minwidth=40)
    def populate(*_):
        words = query.get().casefold().split()
        selected = view.selection()
        view.delete(*view.get_children())
        for board, device in choices:
            data = device['data']
            rating = number(data, 'rating')
            amps = fmt(rating) if rating else '—'
            curve = data.get('characteristic') or '—'
            state = state_of(app.project, device)
            position = 'Åpen' if state == 'open' else 'Lukket' if state == 'closed' else 'Ukjent'
            values = (board['data'].get('tag') or board['name'], data.get('tag') or device['name'],
                      curve, amps, data.get('poles') or '—', position)
            terms = ' '.join(map(str, (*values, board['name'], device['name'], f'{curve}{amps}'))).casefold()
            if all(word in terms for word in words):
                view.insert('', 'end', iid=device['id'], values=values)
        matches = view.get_children()
        if matches:
            current = selected[0] if selected and selected[0] in matches else matches[0]
            view.selection_set(current)
            view.focus(current)
        state = 'normal' if matches else 'disabled'
        join.configure(state=state)
        choose.configure(state=state)
        if choices:
            note.set(f'{len(matches)} ledige avganger i tegningen.')
    fields = ttk.Frame(frame)
    fields.pack(fill='x', pady=8)
    ttk.Label(fields, text='Kabellengde [m] (valgfritt)').pack(side='left')
    length = ttk.Entry(fields, width=10)
    length.pack(side='left', padx=8)
    note = tk.StringVar(value='' if choices else 'Ingen ledige avganger. Se etter vern med intern forbindelse fra tavlen og uten registrert belastning eller utgående forbindelse.')
    ttk.Label(frame, textvariable=note, wraplength=435).pack(anchor='w')
    footer = ttk.Frame(frame)
    footer.pack(fill='x', pady=(6, 0))

    def connect(pick=False):
        selected = view.selection()
        if not selected:
            note.set('Velg en avgang i listen.')
            return
        raw = length.get().strip()
        distance = number({'m': raw}, 'm') if raw else None
        if raw and distance is None:
            note.set('Oppgi en positiv kabellengde i meter eller la feltet stå åpent.')
            length.focus_set()
            return
        if selected[0] not in {device['id'] for _, device in spare_feeders(app.project, load_id)}:
            note.set('Avgangen er ikke lenger tilgjengelig for denne lasten. Åpne listen på nytt.')
            return
        edge = app.connect(selected[0], load_id, length_m=distance)
        if edge:
            win.destroy()
            if pick:
                app.cable_table()

    ttk.Button(footer, text='Avbryt', command=win.destroy).pack(side='left')
    choose = ttk.Button(footer, text='Koble til og velg kabel…', command=lambda: connect(True))
    choose.pack(side='right')
    join = ttk.Button(footer, text='Koble til', command=connect)
    join.pack(side='right', padx=6)
    query.trace_add('write', populate)
    populate()
    view.bind('<Return>', lambda _event: connect())
    win.bind('<Escape>', lambda _event: win.destroy())
    win.grab_set()
    view.focus_set()
