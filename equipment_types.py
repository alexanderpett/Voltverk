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
}
PREFIX = dict(
    zip(NAMES, ("G", "T", "Q", "L", "X", "Q", "K", "F", "U", "UPS", "U", "TR", "M", "X", "E", "JB", "QS"))
)

# Generatorer bruker samme prosjektformat som andre spenningskilder.
DRAW_TOOLS = {**NAMES, "generator": "Generator"}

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
)


# These loads all allow downstream connections and use the same demand model.
LOAD_TYPES = ("load", "socket", "lamp")


def object_data_sets(obj):
    """Include inactive load data when maintaining references to drawing objects."""
    yield obj["data"]
    if obj.get("kind") in LOAD_TYPES:
        yield from obj.get("inactive_load_data", {}).values()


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
