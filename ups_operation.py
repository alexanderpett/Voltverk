"""Steady-state UPS transfer paths. Only the selected input supplies the output."""

from collections import defaultdict
from engine import fmt, number, ref

MODES = {"ups_normal": "Normaldrift (likeretter)", "ups_bypass": "Bypass forsyner lasten"}


def operating_mode(project, node):
    cfg = project.get("settings", {})
    mode = cfg.get("scenarios", {}).get(cfg.get("scenario", ""), {}).get(node["id"])
    if mode in MODES:
        return mode
    return {"supplying": "ups_bypass", "inhibited": "ups_normal",
            "absent": "ups_normal"}.get(node["data"].get("ups_bypass_mode"))


def case_network(project):
    """Split the inactive input into an independent energized terminal for this analysis only."""
    incoming = defaultdict(list)
    for edge in project["edges"]:
        incoming[edge["target"]].append(edge)
    nodes = []
    unused = {}
    occupied = {obj["id"] for obj in project["nodes"]}
    diagnostics = []
    for node in project["nodes"]:
        uid, data = node["id"], node["data"]
        if node["kind"] != "ups":
            nodes.append(node)
            continue
        mode = operating_mode(project, node)
        feeders = [edge["source"] for edge in incoming[uid]]
        rect = data.get("ups_rectifier_feed_id")
        bypass = data.get("ups_bypass_feed_id")
        if mode is None:
            nodes.append(node)
            continue
        if mode == "ups_normal" and not bypass and len(feeders) <= 1:
            nodes.append(node)
            continue
        valid = (bool(rect and bypass and rect != bypass)
                 and len(feeders) == 2 and set(feeders) == {rect, bypass})
        if not valid:
            nodes.append(dict(node, _ups_path="unknown"))
            diagnostics.append((node, "pending", "Knytt den faktiske likeretter- og bypassmatingen "
                                "til to forskjellige innkommende forbindelser under Bypass og feildata."))
            continue
        standby_id = "@ups-terminal:" + uid
        while standby_id in occupied:
            standby_id = "@" + standby_id
        occupied.add(standby_id)
        through_bypass = mode == "ups_bypass"
        idle_source = rect if through_bypass else bypass
        inactive = next(edge for edge in incoming[uid] if edge["source"] == idle_source)
        unused[inactive["id"]] = standby_id
        # No through current in the open bypass leg. A live rectifier can still
        # take charging/auxiliary power with its inverter off the output bus.
        if through_bypass:
            label = "Likeretter i bypass"
            kw = number(data, "ups_charger_kw", zero=True) if ref(data, "ups_charger_ref") else None
            pf = 1 if kw == 0 else number(data, "ups_charger_pf")
            standby = {"kw": kw, "pf": pf}
        else:
            label, standby = "Åpent omløp", {"kw": 0, "pf": 1}
        transfer_data = data
        if through_bypass:
            # Local input settings describe the rectifier. Obtain the active bypass
            # supply settings from its feeder, independently of the normal input.
            transfer_data = {k: v for k, v in data.items()
                             if k not in ("system", "voltage", "frequency", "earthing")}
        nodes.extend((dict(node, data=transfer_data, _ups_path=mode),
                      dict(node, id=standby_id, name=node["name"] + " · " + label,
                           kind="load", data=standby, _ups_owner=uid,
                           _ups_terminal=label)))
    edges = [dict(e, target=unused[e["id"]], _ups_unused=True)
             if e["id"] in unused else e for e in project["edges"]]
    return dict(project, nodes=nodes, edges=edges), diagnostics


def input_model(node, feeder, basis):
    """Return a copy of converter input for this path; never reuse inverter faults on bypass."""
    d = node["data"]
    mode = node.get("_ups_path")
    # Older drawings can explicitly disconnect the normal feed with a breaker and
    # leave only the bypass alive. Its presence does not prove the UPS transferred.
    if mode is None and feeder is not None and feeder == d.get("ups_bypass_feed_id"):
        mode = "unknown"
    if mode not in ("ups_bypass", "unknown"):
        return d, None
    data = {key: value for key, value in d.items()
            if not key.startswith(("ac_", "dc_", "loop_"))
            and key not in ("input_kw", "efficiency", "input_pf", "input_ref", "output_ref")}
    if mode == "unknown":
        return data, ("pending", "Velg og dokumenter hvilken inngang som forsyner UPS-lasten "
                      "i Driftsscenario. Vekselretterens data kan ikke brukes som bypassdata.")
    reason = ""
    if not ref(d, "ups_bypass_ref"):
        reason = "Oppgi dokumentgrunnlag for drift via statisk omløpsbryter."
    elif (basis.get("system") not in ("AC1", "AC3") or basis.get("system") != d.get("output_system")
          or not number(basis, "voltage") or number(basis, "voltage") != number(d, "output_voltage")
          or not number(basis, "frequency") or number(basis, "frequency") != number(d, "output_frequency")
          or (d.get("ups_bypass_voltage") not in (None, "") and
              number(d, "ups_bypass_voltage") != number(basis, "voltage"))
          or (d.get("ups_bypass_frequency") not in (None, "") and
              number(d, "ups_bypass_frequency") != number(basis, "frequency"))):
        reason = ("Kontroller nominell spenning, strømart/faseantall og frekvens på bypassmating "
                  "og UPS-utgang. Direkte statisk omløp forutsetter samsvar.")
    if reason:
        return data, ("pending", reason)
    doc = ref(d, "ups_bypass_ref")
    data.update(output_ref=doc, efficiency=d.get("ups_bypass_efficiency"),
                input_pf=d.get("ups_bypass_pf"), input_ref=doc)
    return data, ("calculated", f"Lasten mates via statisk omløpsbryter ved "
                  f"{fmt(number(basis, 'voltage'))} V. {doc}. Kortslutningsforløp, "
                  "spenningsfall over bryter og overgang mellom driftsformene trenger egne data.")
