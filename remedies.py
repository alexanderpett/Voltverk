"""User-reviewed corrections; candidates are recalculated before committing to the editor."""

from copy import deepcopy

import tkinter as tk
from tkinter import ttk, messagebox
from engineering import active_edges, evaluate
from result_values import requirement


def protecting_device(project, edge):
    incoming = {e["target"]: e["source"] for e in active_edges(project)}
    direction = next((e for e in active_edges(project) if e["id"] == edge["id"]), None)
    if not direction:
        return None
    nodes = {n["id"]: n for n in project["nodes"]}
    i = direction["source"]
    while i in nodes:
        n = nodes[i]
        if n["kind"] in ("breaker", "motor_protection"):
            return n
        if n["kind"] in ("vfd", "ups", "transformer", "inverter"):
            break
        i = incoming.get(i)
    return None


def candidate_model(project, scope, uid, data):
    trial = deepcopy(project)
    obj = next(o for o in trial["nodes" if scope == "node" else "edges"] if o["id"] == uid)
    obj["data"] = deepcopy(data)
    if scope == "node" and obj["kind"] in ("breaker", "motor_protection"):
        for e in trial["edges"]:
            if (
                e["data"].get("time_device_id") == uid
                or (p := protecting_device(trial, e)) is not None
                and p["id"] == uid
            ):
                for key in ("time", "time_ref", "time_fault_a", "let_through_i2t", "pe_i2t"):
                    e["data"].pop(key, None)
    return trial


def select_change(app, r, owner, win, option, proposed=None):
    from cable_table import choose_cable
    from equipment_library import choose_equipment, apply_equipment

    before = app.calculate()
    scope, uid = owner
    obj = app.item(owner)
    proposal_rows = None
    if proposed is not None:
        data = proposed
    elif option == "cable":
        out = choose_cable(win, app.project, obj)
        if not out:
            return
        proposal_rows, data = out
    else:
        amps = next(
            (
                c.get("current_a")
                for c in before
                if c["scope"] == "node" and c["id"] == uid and c.get("current_a") is not None
            ),
            None,
        )
        profile = choose_equipment(win, kind=obj["kind"], initial=obj, load_a=amps)
        if not profile:
            return
        data = apply_equipment(obj, profile)
    trial = candidate_model(app.project, scope, uid, data)
    if proposal_rows is not None:
        trial["settings"]["cable_table"] = proposal_rows
    after = evaluate(trial)

    def signature(row):
        return row["scope"], row["id"], row["title"]

    target = next((row for row in after if signature(row) == signature(r)), None)
    old = {signature(row): row for row in before}
    diffs = []
    for row in after:
        prev = old.get(signature(row), {})
        if prev.get("status") != row["status"]:
            diffs.append(
                f"{row['id']} · {row['title']}: {display(prev.get('status'))} → {display(row['status'])}"
            )
    confirm = tk.Toplevel(win)
    confirm.title("Bekreft endring")
    confirm.transient(win)
    f = ttk.Frame(confirm, padding=14)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text="Konsekvens i aktivt driftsscenario", font=("Segoe UI", 13, "bold")).pack(
        anchor="w"
    )
    detail = [f"{obj.get('name') or uid} · " + ("Kabel" if option == "cable" else "Vern")]
    for k in sorted(data.keys() | obj["data"].keys()):
        if data.get(k) != obj["data"].get(k) and k not in (
            "equipment_profile_fields",
            "curve_points",
            "cable_basis",
        ):
            detail.append(f"{k}: {obj['data'].get(k, '—')} → {data.get(k, '—')}")
    detail += [
        "",
        "Valgt kontroll",
        r["detail"],
        "Etter endring: "
        + (
            display(target["status"]) + " · " + target["detail"]
            if target
            else "Kontrollen inngår ikke i resultatet."
        ),
        "",
        "Endret status i nettet",
        *(diffs or ["Ingen statusendringer."]),
    ]
    t = tk.Text(f, width=84, height=20, wrap="word")
    t.pack(fill="both", expand=True)
    t.insert("end", "\n".join(detail))
    t.configure(state="disabled")

    def commit():
        if app.record() is False:
            return False
        app.project = trial
        app.selection = owner
        app.update_all()
        confirm.destroy()
        win.destroy()
        app.note("Endringen er utført og beregnet. Angre med Ctrl+Z.")

    bar = ttk.Frame(f)
    bar.pack(fill="x", pady=6)
    ttk.Button(bar, text="Avbryt", command=confirm.destroy).pack(side="right")
    ttk.Button(bar, text="Bekreft endring", command=commit).pack(side="right", padx=5)
    confirm.grab_set()


def display(status):
    return {
        "pass": "Innenfor",
        "fail": "Avvik",
        "pending": "Mangler grunnlag",
        "skipped": "Utelatt",
        "calculated": "Beregnet",
    }.get(status, "—")


def recommend_cable(project, row):
    if row["scope"] != "edge" or row["status"] != "fail":
        return None
    from cable_table import cable_network, larger_installations

    edge = next(e for e in project["edges"] if e["id"] == row["id"])
    network = cable_network(project, edge)
    for data in larger_installations(edge["data"], network):
        trial = candidate_model(project, "edge", edge["id"], data)
        if any(
            r["id"] == row["id"]
            and r["scope"] == "edge"
            and r["title"] == row["title"]
            and r["status"] == "pass"
            for r in evaluate(trial)
        ):
            return data["cable_basis"]["name"], data
    return None


def recommend_breaker(project, row, device):
    """Substitute within a verified catalog series only, preserving pole count and curve class."""
    if row.get("key") != "protection" or row.get("status") != "fail":
        return None
    from engineering import resolve_settings
    from equipment_library import supplied_profiles, apply_equipment

    supply = resolve_settings(project, "node", device["id"])
    if supply.get("system") not in ("AC1", "AC3"):
        return None
    model = device["data"].get("model")
    profiles = supplied_profiles()
    original = next(
        (
            p
            for p in profiles
            if p["kind"] == device["kind"]
            and p["data"].get("model") == model
            and p["data"].get("manufacturer") == device["data"].get("manufacturer")
        ),
        None,
    )
    if not original:
        return None
    data = original["data"]
    if not data.get("icn_ref") or not data.get("icn_voltage") or data.get("adjustable_ir"):
        return None
    ib, iz = row.get("ib_a", row.get("actual")), row.get("iz_a", row.get("limit"))
    if not all(isinstance(v, (float, int)) for v in (ib, iz)):
        return None
    try:
        volts = float(supply["voltage"])
    except (KeyError, TypeError, ValueError):
        return None
    if volts > 400:
        return None
    candidates = [
        p
        for p in profiles
        if p["kind"] == device["kind"]
        and not p["data"].get("adjustable_ir")
        and p["data"].get("manufacturer") == data.get("manufacturer")
        and p["data"].get("description") == data.get("description")
        and p["data"].get("icn_ref") == data.get("icn_ref")
        and p["data"].get("icn_voltage") == data.get("icn_voltage")
        and p["data"].get("poles") == data.get("poles")
        and ib <= p["data"].get("rating", 0) <= iz
        and p["data"].get("rating", 0) < device["data"].get("rating", 0)
    ]
    for p in sorted(candidates, key=lambda p: -p["data"]["rating"]):
        revised = apply_equipment(device, p)
        trial = candidate_model(project, "node", device["id"], revised)
        if any(
            r["scope"] == "edge"
            and r["id"] == row["id"]
            and r["key"] == "protection"
            and r["status"] == "pass"
            for r in evaluate(trial)
        ):
            return p["name"], revised
    return None


def review_result(app):
    if not app.inspector.flush():
        return
    ids = app.result_list.selection()
    row = app.report_rows.get(ids[0]) if ids else None
    if not row:
        messagebox.showinfo(
            "Vurder tiltak",
            "Velg en kontroll i resultatlisten. Kjør beregning med F5 for å fylle listen.",
            parent=app.root,
        )
        return
    key = (row["scope"], row["id"])
    obj = app.item(key)
    if not obj:
        return
    w = tk.Toplevel(app.root)
    w.title("Vurder tiltak")
    w.transient(app.root)
    f = ttk.Frame(w, padding=16)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text=row["title"], font=("Segoe UI", 14, "bold")).pack(anchor="w")
    for text in [obj.get("name") or obj["id"], "Grunnlag: " + requirement(row), row["detail"]]:
        ttk.Label(f, text=text, wraplength=530).pack(anchor="w", pady=4)

    def details():
        w.destroy()
        app.select(key)
        app.open_circuit()

    if (
        key[0] == "edge"
        and obj["data"].get("kind") != "wire"
        and row["key"] in ("ampacity", "protection", "drop", "i2", "thermal")
    ):
        ttk.Label(
            f,
            text="Prøv et større tverrsnitt med samme forlegningsforhold. For samordning kan et annet vern vurderes når lasten tåler ny merkestrøm.",
            wraplength=520,
        ).pack(anchor="w", pady=5)
        suggestion = recommend_cable(app.project, row)
        if suggestion:
            name, data = suggestion
            ttk.Button(
                f,
                text="Forhåndsvis forslag: " + name,
                command=lambda: select_change(app, row, key, w, "cable", data),
            ).pack(fill="x", pady=2)
        ttk.Button(
            f, text="Prøv annen kabel…", command=lambda: select_change(app, row, key, w, "cable")
        ).pack(fill="x", pady=2)
        dev = protecting_device(app.project, obj)
        if dev:
            alternative = recommend_breaker(app.project, row, dev)
            if alternative:
                title, candidate = alternative
                ttk.Button(
                    f,
                    text="Forhåndsvis alternativt vern: " + title,
                    command=lambda: select_change(app, row, ("node", dev["id"]), w, "device", candidate),
                ).pack(fill="x", pady=2)
            ttk.Button(
                f,
                text="Prøv annet oppstrømsvern…",
                command=lambda: select_change(app, row, ("node", dev["id"]), w, "device"),
            ).pack(fill="x", pady=2)
    elif obj.get("kind") in ("breaker", "motor_protection"):
        ttk.Button(
            f, text="Prøv annet vern…", command=lambda: select_change(app, row, key, w, "device")
        ).pack(fill="x", pady=2)
    ttk.Button(f, text="Åpne objektets egenskaper…", command=details).pack(fill="x", pady=2)
    ttk.Button(f, text="Lukk", command=w.destroy).pack(anchor="e", pady=4)
    w.grab_set()
