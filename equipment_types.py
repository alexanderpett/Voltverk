"""Kinds persisted in version 2 drawings. Older projects retain their identifiers."""

NAMES = {
    "source": "Foranliggende nett",
    "board": "Fordeling",
    "breaker": "Overstrømsvern",
    "load": "Last",
    "junction": "Knutepunkt",
    "switch": "Lastbryter",
    "contactor": "Kontaktor",
    "motor_protection": "Motorvern",
    "vfd": "Frekvensomformer",
    "ups": "UPS",
    "inverter": "Vekselretter",
    "transformer": "Transformator",
    "motor": "Motor",
    "socket": "Stikkontakt",
    "lamp": "Belysningsarmatur",
    "junction_box": "Koblingsboks",
    "bus_tie": "Seksjonsbryter",
    "rcd": "Jordfeilbryter",
}
PREFIX = dict(
    zip(NAMES, ("G", "T", "Q", "L", "X", "Q", "K", "F", "U", "UPS", "U", "TR", "M", "X", "E", "JB", "QS", "FI"))
)

# Drawing shortcuts store actual project kinds, not fictitious product data.
GEAR_TOOLS = {
    "breaker": ("breaker", "Vern", ""),
    "mcb": ("breaker", "Automatsikring", "Automatsikring"),
    "mccb": ("breaker", "Effektbryter", "Effektbryter"),
    "rcd": ("rcd", "Jordfeilbryter", "Jordfeilbryter"),
    "rcbo": ("breaker", "Jordfeilautomat", "Jordfeilautomat"),
    "electronic_dc": ("breaker", "Elektronisk vern DC", "Elektronisk vern DC"),
    "fuse": ("breaker", "Smeltesikring", "Smeltesikring"),
    "motor_protection": ("motor_protection", "Motorvern", ""),
    "switch": ("switch", "Lastbryter", ""),
    "switch_disconnector": ("switch", "Lastskillebryter", "Lastskillebryter"),
}
GEAR_GROUPS = {
    "Forsyning og fordeling": ("source", "generator", "board", "junction", "junction_box"),
    "Vern": ("breaker", "mcb", "mccb", "rcd", "rcbo", "fuse", "motor_protection", "electronic_dc"),
    "Brytere og kontaktorer": ("switch", "switch_disconnector", "bus_tie", "contactor"),
    "Omforming og UPS": ("transformer", "ups", "inverter", "vfd"),
    "Belastninger": ("load", "motor", "socket", "lamp"),
}
DRAW_TOOLS = {**NAMES, "generator": "Generator", **{k: v[1] for k, v in GEAR_TOOLS.items()}}
GEAR_ALIASES = {
    "elektronisk vern dc": "electronic_dc",
    "mcb": "mcb", "automatsikring": "mcb", "automatsikring dc": "mcb",
    "mccb": "mccb", "acb": "mccb", "effektbryter": "mccb",
    "rcbo": "rcbo", "jordfeilautomat": "rcbo", "rcd": "rcd", "rccb": "rcd", "jordfeilbryter": "rcd",
    "sikring": "fuse", "smeltesikring": "fuse", "fuse": "fuse",
    "motorvernbryter": "motor_protection", "lastskillebryter": "switch_disconnector",
}


def draw_component(tool):
    """One source of initial kind and data for the palette and the placed apparatus."""
    if tool == "generator":
        return "source", {"source_type": "generator"}
    if tool in GEAR_TOOLS:
        kind, _, device = GEAR_TOOLS[tool]
        return kind, {"device_class": device} if device else {}
    return tool, {}


def gear_type(kind, data):
    if kind in ("motor_protection", "rcd"):
        return kind
    device = str(data.get("device_class") or "").casefold().strip()
    variant = GEAR_ALIASES.get(device, kind)
    if kind == "switch":
        return variant if variant == "switch_disconnector" else "switch"
    if kind == "breaker":
        return variant if variant in GEAR_GROUPS["Vern"] else "breaker"
    return None


def stored_gear_kind(kind, data):
    # Older version-2 projects could only store a standalone RCCB as a breaker.
    if kind == "breaker" and gear_type(kind, data) == "rcd":
        return "rcd"
    return kind


def component_caption(kind, data):
    if kind == "source":
        return source_caption(data)
    return DRAW_TOOLS.get(gear_type(kind, data) or kind, kind)


def source_kind(data):
    if data.get("system") == "DC" or data.get("source_type") == "dc":
        return "dc"
    return "generator" if data.get("source_type") == "generator" else "network"


def source_caption(data):
    return {"dc": "DC-kilde", "generator": "Generator", "network": "Foranliggende nett"}[source_kind(data)]


# References to nodes must follow new IDs when a network is copied or inserted.
NODE_REFERENCE_FIELDS = (
    "time_device_id", "ex_protection_id", "bound_device_id", "ext_device_id",
    "ext_fault_protection_id", "ups_rectifier_feed_id", "ups_bypass_feed_id",
    "shock_ads_device_id", "shock_ads_source_id",
    "starter_contactor_id",
)


# These loads all allow downstream connections and use the same demand model.
LOAD_TYPES = ("load", "socket", "lamp")


def object_data_sets(obj):
    """Include archived type-specific data when maintaining drawing references."""
    yield obj["data"]
    if obj.get("kind") in LOAD_TYPES:
        yield from obj.get("inactive_load_data", {}).values()
    if obj.get("kind") in ("breaker", "rcd", "motor_protection", "switch"):
        yield from obj.get("inactive_switchgear_data", {}).values()


def remap_node_references(obj, identities, *, keep_external):
    for data in object_data_sets(obj):
        for field in NODE_REFERENCE_FIELDS:
            old = data.get(field)
            if old in identities:
                data[field] = identities[old]
            elif old and not keep_external:
                data.pop(field, None)


def ups_input_offsets(nodes, edges):
    """Drawing positions of separate incoming UPS leads, keyed by connection ID."""
    by_id = {node["id"]: node for node in nodes}
    feeders = {}
    for edge in edges:
        target = by_id.get(edge["target"])
        if target and target["kind"] == "ups":
            feeders.setdefault(target["id"], []).append(edge)
    offsets = {}
    for target_id, incoming in feeders.items():
        if len(incoming) < 2:
            continue
        data = by_id[target_id]["data"]
        rectifier = data.get("ups_rectifier_feed_id")
        bypass = data.get("ups_bypass_feed_id")

        def terminal_order(edge):
            source = edge["source"]
            order = -1 if source == rectifier else 1 if source == bypass else 0
            return (order, by_id.get(source, {}).get("x", 0), source, edge["id"])

        for index, edge in enumerate(sorted(incoming, key=terminal_order)):
            offsets[edge["id"]] = -8 + 16 * index / (len(incoming) - 1)
    return offsets
