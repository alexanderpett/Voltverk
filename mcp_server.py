"""Local stdio MCP tool server. File access is limited to launch arguments."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project import new_project, validate_project
from project_sessions import HISTORY_KEY, blank_history, comparison, split_document
from equipment_types import NAMES

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_BYTES = 16 * 1024 * 1024


def fingerprint(model):
    return hashlib.sha256(
        json.dumps(
            model, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def validate_draft(p):
    validate_project(p)
    if HISTORY_KEY in p:
        raise ValueError("Endringsforslag skal bare inneholde arbeidsmodellen. Revisjonshistorikken forvaltes av prosjektfilen.")
    if len(p["nodes"]) + len(p["edges"]) > 10000:
        raise ValueError("Forslag er begrenset til 10 000 objekter.")
    return p


def read_proposal(path, project):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Forslaget overskrider filgrensen.")
    obj = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(obj, dict)
        or not isinstance(obj.get("summary"), str)
        or obj.get("format") != "voltverk-proposal/1"
        or obj.get("base_sha256") != fingerprint(project)
    ):
        raise ValueError(
            "Forslaget tilhører en annen prosjektrevisjon. Åpne utgangspunktet eller generer et nytt forslag."
        )
    validate_draft(obj["project"])
    return obj


def proposal(base, project, summary):
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Oppgi hva forslaget endrer.")
    return {
        "format": "voltverk-proposal/1",
        "base_sha256": fingerprint(base),
        "summary": summary,
        "project": validate_draft(project),
    }


def definitions(writable):
    base = {"type": "object", "properties": {}, "additionalProperties": False}
    tools = [
        {
            "name": "project_read",
            "description": "Les prosjektmodellen som brukeren har valgt ved oppstart.",
            "inputSchema": base,
        },
        {
            "name": "model_contract",
            "description": "Returner objekttyper, felt, enheter og format for dokumenthenvisninger.",
            "inputSchema": base,
        },
        {
            "name": "evaluate_model",
            "description": "Beregn den åpne modellen eller en foreslått modell i minnet.",
            "inputSchema": {**base, "properties": {"project": {"type": "object"}}},
        },
    ]
    tools.append(
        {
            "name": "catalog_search",
            "description": "Søk i medleverte kabel- og utstyrsdata med kildehenvisninger.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "type": {"type": "string", "enum": ["kabel", "utstyr"]},
                    "offset": {"type": "integer", "minimum": 0},
                },
                "required": ["query", "type"],
                "additionalProperties": False,
            },
        }
    )
    tools.append({
        "name": "protection_pair_readout",
        "description": "Les tidsmargin og produsentgrense for det valgte vernet og nærmeste aktive oppstrømsvern. "
                       "Uten avlesningsstrøm brukes lokal Ik maks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "downstream_id": {"type": "string"},
                "current_a": {"type": "number", "exclusiveMinimum": 0},
            },
            "required": ["downstream_id"],
            "additionalProperties": False,
        },
    })
    tools.extend([
        {"name": "revision_list", "description": "List navngitte prosjektrevisjoner med bruker og tid.", "inputSchema": base},
        {"name": "revision_compare", "description": "Vis feltendringer fra en navngitt revisjon til innlest prosjekt.",
         "inputSchema": {"type": "object", "properties": {"label": {"type": "string"}},
                         "required": ["label"], "additionalProperties": False}},
    ])
    if writable:
        tools.append(
            {
                "name": "stage_proposal",
                "description": "Skriv ett separat forslag for manuell gjennomgang i Voltverk. Krever ny utfil.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"project": {"type": "object"}, "summary": {"type": "string"}},
                    "required": ["project", "summary"],
                    "additionalProperties": False,
                },
            }
        )
    return tools


def contract():
    import inspector
    from inspector import Field
    from standard_basis import DEFAULT_PROFILE, PROFILE_LABELS, PROFILE_STANDARDS

    fields = {}
    for item in vars(inspector).values():
        for f in item if isinstance(item, tuple) else (item,):
            if isinstance(f, Field):
                fields[f.key] = f.label

    return dict(
        version=2,
        kinds=NAMES,
        structure=new_project(),
        node={
            "id": "stable-id",
            "name": "equipment label",
            "kind": "board",
            "x": 200,
            "y": 120,
            "data": {
                "tag": "T1",
                "system": "AC3",
                "voltage": 400,
                "standard_profile": "quarters",
                "source_reference": "Dokument, revisjon, side og tabell",
            },
        },
        edge={
            "id": "edge-id",
            "name": "W1",
            "source": "upstream node id",
            "target": "downstream node id",
            "data": {"kind": "cable"},
        },
        units={
            "voltage": "V, line-to-line for AC3",
            "frequency": "Hz",
            "kw": "electrical input kW",
            "pf": "lagging fraction",
            "rating": "A",
            "capacity": "A",
            "existing_a": "A excluding drawn loads",
        },
        fields=fields,
        inheritance="Elektriske driftsdata følger aktiv matevei. Normgrunnlaget følger anleggsdelen på tegningen, også ved bytte av mating.",
        standards={
            "default": DEFAULT_PROFILE,
            "profiles": {key: {"label": label, "standards": PROFILE_STANDARDS.get(key, "")}
                         for key, label in PROFILE_LABELS.items()},
            "project": "Sett standard_profile i settings.defaults. For custom ligger valgte standarder og utgaver i standard.",
            "local": "Sett standard_profile i data for en komponent eller forbindelse. Utgående kurser arver valget. For bare objektet, legg standard_profile og standard i local_only_settings. Fjern det lokale valget for å gjenoppta arv.",
            "results": "standard viser prosjekteringsgrunnlaget. criterion_reference viser grunnlaget for den enkelte kontrollen. Uavklarte eller manglende kontroller kan ikke brukes som bekreftelse på samsvar.",
        },
        scenario={
            "settings": {
                "scenario": "A forsyner B",
                "scenarios": {"A forsyner B": {"source-id": "open", "tie-id": "closed"}},
            }
        },
        source_types={"network": "AC-nett med oppgitte verdier", "generator": "Generator", "dc": "Likestrømskilde"},
        ups_feeds="Koble normal og bypass som separate forbindelser. Registrer terminalenes mateobjekter og velg driftsform i aktuelt scenario.",
        source_example="Se source_studies på en mating med dokumentert feilgrunnlag. Behold kildehenvisning, feiltype, fase-/linjespenning og separat min/maks. Manglende spenningsfaktor skal stå åpen.",
        guidance="Utelat ukjente verdier. Dokumenter kilde og driftsscenario. Skill mellom RMS og toppstrøm og mellom feiltypene. Ingen beregning skal implisitt bekrefte normoppfyllelse.",
    )


def _write_proposal(out, payload, numbered):
    """Only generate siblings of the launch-time path. Never clobber an older suggestion."""
    for n in range(1, 1001 if numbered else 2):
        path = out if n == 1 else out.with_name(f"{out.stem}.{n}{out.suffix}")
        try:
            with path.open("xb") as f:
                f.write(payload)
            return path.name
        except FileExistsError:
            if not numbered:
                raise
    raise ValueError("Forslagsmappen er full. Arkiver eldre forslag og prøv igjen.")


def handle(msg, model, out, history=None, *, numbered=False):
    method = msg.get("method")
    if "id" not in msg:
        return None

    def response(result):
        return {"jsonrpc": "2.0", "id": msg["id"], "result": result}

    if method == "initialize":
        requested = msg.get("params", {}).get("protocolVersion")
        return response(
            {
                "protocolVersion": requested if requested in PROTOCOLS else PROTOCOLS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "voltverk-local", "version": "2026.12.4"},
            }
        )
    if method == "ping":
        return response({})
    if method == "tools/list":
        return response({"tools": definitions(out is not None)})
    if method != "tools/call":
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "Unknown method"}}
    params = msg.get("params", {})
    name = params.get("name")
    args = params.get("arguments", {})
    try:
        if name == "project_read":
            value = {"project": model, "base_sha256": fingerprint(model)}
        elif name == "protection_pair_readout":
            from coordination_export import pair_readout
            from protection_study import PROTECTION
            ident = args["downstream_id"]
            if not any(n["id"] == ident and n["kind"] in PROTECTION for n in model["nodes"]):
                raise ValueError("Velg objekt-ID for et vern i den innleste modellen.")
            value = pair_readout(model, ident, args.get("current_a"))
        elif name == "revision_list":
            revisions = (history or blank_history())["revisions"]
            value = [{key: item[key] for key in ("label", "at", "by")} for item in revisions]
        elif name == "revision_compare":
            revisions = (history or blank_history())["revisions"]
            entry = next((item for item in revisions if item["label"] == args["label"]), None)
            if entry is None:
                raise ValueError("Revisjonen finnes ikke i den innleste prosjektfilen.")
            value = {"label": entry["label"], "changes": comparison(entry["model"], model)}
        elif name == "model_contract":
            value = contract()
        elif name == "catalog_search":
            from cable_catalog import standard_rows
            from equipment_library import supplied_profiles

            if args.get("type") not in ("utstyr", "kabel"):
                raise ValueError("Velg kabel eller utstyr.")
            terms = str(args["query"]).casefold().split()
            records = standard_rows() if args["type"] == "kabel" else supplied_profiles()
            selected = [
                r
                for r in records
                if all(
                    q
                    in (
                        str(r.get("name", ""))
                        + " "
                        + str(r.get("family", ""))
                        + " "
                        + str(r.get("data", {}).get("manufacturer", ""))
                    ).casefold()
                    for q in terms
                )
            ]
            start = max(0, int(args.get("offset", 0)))
            value = {"count": len(selected), "offset": start, "records": selected[start : start + 20]}
        elif name == "evaluate_model":
            from engineering import evaluate

            value = evaluate(validate_draft(args.get("project", model)))
        elif name == "stage_proposal" and out is not None:
            obj = proposal(model, args["project"], args["summary"])
            payload = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False).encode()
            if len(payload) > MAX_BYTES:
                raise ValueError("Forslaget er for stort.")
            name = _write_proposal(out, payload, numbered)
            value = {"status": "awaiting_user_review", "file": name}
        else:
            raise ValueError("Ukjent eller deaktivert verktøy.")
        return response(
            {
                "content": [
                    {"type": "text", "text": json.dumps(value, ensure_ascii=False, allow_nan=False)}
                ]
            }
        )
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        return response({"isError": True, "content": [{"type": "text", "text": str(exc)}]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--proposal", type=Path)
    parser.add_argument("--number-proposals", action="store_true",
                        help="Create numbered siblings when the specified proposal file already exists.")
    opts = parser.parse_args()
    if opts.proposal and opts.proposal.suffix != ".voltforslag":
        parser.error("Use .voltforslag as proposal extension.")
    model, history = split_document(opts.project.read_bytes())
    for line in sys.stdin.buffer:
        try:
            if len(line) > MAX_BYTES:
                raise ValueError("Message too large")
            msg = json.loads(line)
            if not isinstance(msg, dict):
                raise ValueError("Invalid JSON-RPC request")
            result = handle(msg, model, opts.proposal, history, numbered=opts.number_proposals)
        except (ValueError, TypeError, RecursionError):
            result = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Invalid request"},
            }
        if result is not None:
            sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode() + b"\n")
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
