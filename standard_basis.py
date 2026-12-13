"""Installation design standards and documented overload criteria along the drawn feeders.

Normative boundaries belong to the installation. Switching a feeder changes
electrical results, but does not reclassify the accommodation or Ex area.
"""
from collections import defaultdict, deque
from dataclasses import dataclass, replace
import re

from engine import number, ref
from overload import IEC_OVERLOAD_RULE

DEFAULT_PROFILE = "base"
PROFILE_LABELS = {
    "base": "NEK 400 og IEC 60364",
    "iec": "IEC 60364",
    "offshore": "Offshoreinstallasjon",
    "quarters": "Boligkvarter",
    "custom": "Egendefinert",
    "none": "Uten standardgrunnlag",
}
PROFILE_STANDARDS = {
    "base": "NEK 400:2026; IEC 60364",
    "iec": "IEC 60364",
    "offshore": "IEC 61892; IEC 60364; IEC 60079-14",
    "quarters": "NEK 400:2026",
}
PROFILE_KEYS = ("standard_profile", "standard")
RULE_KEYS = ("i2_factor", "i2_rule_ref")
FIELDS = (*PROFILE_KEYS, *RULE_KEYS, "standard_conflict", "criterion_conflict", "criterion_scope")
GENERAL_SCOPE = ("Generell overbelastningskontroll etter IEC 60364-4-43:2023. "
                 "Eventuelle særkrav for anleggsdelen vurderes særskilt.")


def _text(raw):
    # Some early projects stored a list of standards rather than a single string.
    if isinstance(raw, list):
        return "; ".join(s.strip() for s in raw if isinstance(s, str) and s.strip())
    return raw.strip() if isinstance(raw, str) else ""


@dataclass(frozen=True)
class Basis:
    profile: str = DEFAULT_PROFILE
    standards: str = PROFILE_STANDARDS[DEFAULT_PROFILE]
    origin: str = "Prosjekt"
    # None means derive the criterion from the chosen profile. A partial
    # explicit pair must stay partial, including when inherited.
    rule: tuple | None = None
    rule_origin: str = ""


def _overlay(before, data, origin, *, forwarded=False):
    if not isinstance(data, dict):
        return before
    hidden = (data.get("local_only_settings") or []) if forwarded else []
    profile = ref(data, "standard_profile")
    custom = _text(data.get("standard"))
    current = before
    if (profile or custom) and not any(k in hidden for k in PROFILE_KEYS):
        if not profile:
            profile = "custom"
        # Unknown future profile IDs always require an explicit basis, and are
        # never silently treated as the base profile.
        norms = PROFILE_STANDARDS.get(profile, custom if profile == "custom" else "")
        if profile not in PROFILE_LABELS:
            profile, norms = "custom", custom or profile
        current = replace(current, profile=profile, standards=norms, origin=origin)
    if (not any(k in hidden for k in RULE_KEYS)
            and any(data.get(k) not in (None, "") for k in RULE_KEYS)):
        current = replace(current, rule=(number(data, "i2_factor"), ref(data, "i2_rule_ref")), rule_origin=origin)
    return current


def _general(profile, standards):
    if profile in PROFILE_STANDARDS:
        return True
    if profile != "custom":
        return False
    # Recognise only an explicitly named IEC series or the exact applicable
    # edition. Older editions, other national texts and arbitrary prose cannot
    # establish the equivalent clause.
    tokens = {v.strip().casefold() for v in re.split(r"[;\n]", standards)}
    return bool(tokens & {"iec 60364", "iec 60364-4-43:2023"})


def _rule_of(state):
    if state.rule is not None:
        return state.rule, state.rule_origin
    if _general(state.profile, state.standards):
        return (1.45, IEC_OVERLOAD_RULE), state.origin
    return (None, ""), state.origin


def _origin(names):
    return " / ".join(sorted(set(names)))


def _resolved(states):
    choices = {(s.profile, s.standards) for s in states}
    origin = _origin(s.origin for s in states)
    src = {"standard": origin, "standard_profile": origin}
    if len(choices) == 1:
        profile, norms = next(iter(choices))
        out = dict(standard_profile=profile, standard=norms, _sources=src)
    else:
        options = sorted({s.standards or PROFILE_LABELS.get(s.profile, s.profile) for s in states})
        out = dict(standard_profile="conflict", standard="Uavklart normgrunnlag", _sources=src,
                   standard_conflict="Mateveiene har ulike normgrunnlag (" + " / ".join(options)
                                     + "). Velg normgrunnlag lokalt for denne anleggsdelen.")
    rules = {_rule_of(s)[0] for s in states}
    # An equal numerical fallback on two differently classified branches
    # is not an adopted local requirement. A common explicit rule can be.
    conflicting = len(rules) != 1 or (len(choices) > 1 and any(s.rule is None for s in states))
    if conflicting:
        out["criterion_conflict"] = "Mateveiene gir et uavklart krav til I₂/Iz. Avklar anleggsdelens normgrunnlag og krav."
        return out
    factor, citation = next(iter(rules))
    rule_source = _origin(_rule_of(s)[1] for s in states)
    if factor is not None:
        out["i2_factor"] = factor
        src["i2_factor"] = rule_source
    if citation:
        out["i2_rule_ref"] = citation
        src["i2_rule_ref"] = rule_source
    if citation == IEC_OVERLOAD_RULE and factor == 1.45:
        out["criterion_scope"] = GENERAL_SCOPE
    return out


def project_basis(project):
    defaults = project.get("settings", {}).get("defaults", {})
    return _resolved({_overlay(Basis(), defaults, "Prosjekt")})


def installation_bases(project):
    """Propagate each distinct basis once per object, including loops and dormant feeds."""
    settings = project.get("settings", {})
    default = _overlay(Basis(), settings.get("defaults", {}), "Prosjekt")
    branches = settings.get("branches") or {}
    nodes = {n["id"]: n for n in project["nodes"]}
    edges = [e for e in project["edges"] if e["source"] in nodes and e["target"] in nodes]
    incoming = {e["target"] for e in edges}
    children = defaultdict(list)
    for edge in edges:
        children[edge["source"]].append(edge)
    records = defaultdict(set)
    seen = set()
    reached = set()

    def through(scope, obj, prior):
        data, uid = obj["data"], obj["id"]
        if data.get("inherit_settings") is False:
            prior = Basis("none", "", uid)
        if scope == "node":
            prior = _overlay(prior, branches.get(uid), "Gren " + uid)
        active = _overlay(prior, data, uid)
        records[scope, uid].add(active)
        return _overlay(prior, data, uid, forwarded=True)

    def walk(queue):
        while queue:
            uid, inherited = queue.popleft()
            if (uid, inherited) in seen:
                continue
            seen.add((uid, inherited))
            reached.add(uid)
            downstream = through("node", nodes[uid], inherited)
            for edge in children[uid]:
                queue.append((edge["target"], through("edge", edge, downstream)))

    starts = [uid for uid, n in nodes.items() if uid not in incoming or n["kind"] == "source"]
    walk(deque((uid, default) for uid in starts))
    # Disconnected directed cycles have no supply boundary. No arbitrary node
    # gets to select the area's standard: seed every node of the unresolved set.
    remaining = set(nodes) - reached
    walk(deque((uid, default) for uid in remaining))
    return {key: _resolved(states) for key, states in records.items()}


def apply_effective(data, effective):
    """Overlay the resolved standards, including genuinely missing/ambiguous limits."""
    result = dict(data)
    for key in FIELDS:
        if key in effective:
            result[key] = effective[key]
        else:
            result.pop(key, None)
    return result


def boundary_settings(imported_defaults, imported_branch):
    """Flatten an imported root's project and branch without copying derived limits."""
    defaults = dict(imported_defaults or {})
    branch = dict(imported_branch or {})
    if not ref(defaults, "standard_profile") and not _text(defaults.get("standard")):
        defaults["standard_profile"] = DEFAULT_PROFILE
    for keys in (PROFILE_KEYS, RULE_KEYS):
        if any(branch.get(k) not in (None, "") for k in keys):
            for k in keys:
                defaults.pop(k, None)
    return {**defaults, **branch}
