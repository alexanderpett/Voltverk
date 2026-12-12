"""Versioned data-only protection catalogue. Also works as a standalone publisher CLI."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

FORMAT = "voltverk.protection/1"
BUNDLED_VERSION = "2026.12.1"
MAX_BYTES = 24 * 1024**2
MAX_ROWS = 10000
MAX_RECORD = 192 * 1024
ID = r"^[a-zA-Z0-9][a-zA-Z0-9._ +()-]{0,119}$"
VERSION = r"^[1-9][0-9]{3}\.(0[1-9]|1[0-2])\.(0|[1-9][0-9]{0,6})$"


def obj(properties, required=None):
    return dict(type="object", additionalProperties=False, properties=properties,
                required=list(properties if required is None else required))


def array(items, size=None):
    return dict(type="array", items=items, minItems=size or 1, maxItems=size or 1024)


def choice(*values):
    return dict(type="string", enum=list(values))


TEXT = dict(type="string", minLength=1, maxLength=4096)
NUMBER = dict(type="number", exclusiveMinimum=0)
NONNEG = dict(type="number", minimum=0)
INTEGER = dict(type="integer", exclusiveMinimum=0)
BOOLEAN = dict(type="boolean")
SAMPLES = array(array(NUMBER, 3))
FIELDS = {
    **dict.fromkeys(("manufacturer model order_code device_class characteristic product_standard equipment_ref "
                    "description curve_ref curve_conditions trip_unit trip_class rating_plug breaking_designation "
                    "icn_voltage icn_standard icn_ref icn1_voltage icn1_standard icn1_ref icu_voltage icu_standard "
                    "icu_ref max_operating_ac_ref residual_ref residual_conditions rcd_type pole_configuration "
                    "etim_class etim_release").split(), TEXT),
    **dict.fromkeys(("rating icn_ka icn1_ka icu_ka max_operating_ac_v frame_iu_a magnetic_setting_a "
                    "curve_setting_a tr_s ii_a residual_ma dc_nominal_v dc_limit_factor dc_module_max_a dc_switching_capacity_a").split(), NUMBER),
    "gtin": dict(type="string", pattern=r"^(?:[0-9]{8}|[0-9]{12,14})$"),
    "operating_system": choice("AC", "AC1", "AC3", "DC"),
    "poles": INTEGER, "adjustable_ir": BOOLEAN, "curve_points": SAMPLES,
    "curve_time_kind": choice("trip", "clearing"),
    "protection_model": choice("micrologic_5_0_ns_standard", "abb_xt4v_160_3p_ekip_dip_lsi", "nsx630n_micrologic_2_3"),
    "curve_graphics": array(obj(dict(name=TEXT, points=SAMPLES, conditions=TEXT))),
    **dict.fromkeys(("thermal_setting_range_a magnetic_setting_range_a instantaneous_a "
                    "short_pickup_ir_range dc_voltage_range_v").split(), array(NUMBER, 2)),
    "short_delay_range_s": array(NONNEG, 2),
    "icu_frequencies_hz": array(NUMBER),
    "icu_ratings": array(obj(dict(min_v=NUMBER, max_v=NUMBER, ka=NUMBER))),
    "dc_channels": INTEGER, "dc_settings_a": array(NUMBER),
    "dc_trip_points": array(obj(dict(current_a=NUMBER, above_threshold=BOOLEAN, lower_s=NONNEG, upper_s=NUMBER, label=TEXT,
                                      condition=TEXT, outcome=TEXT), ("current_a", "label", "condition", "outcome", "upper_s"))),
    "residual_tests": array(obj(dict(current_ma=NUMBER, outcome=choice("no_trip","trip"), lower_s=NONNEG,
                                      upper_s=NUMBER), ("current_ma", "outcome"))),
}
REQUIRED = "manufacturer model order_code equipment_ref operating_system rating poles".split()
PROFILE = obj(dict(id=dict(type="string", pattern=ID), name=TEXT, kind=choice("breaker", "motor_protection","rcd"),
                   data=obj(FIELDS, REQUIRED)))
PROFILE["$schema"] = "https://json-schema.org/draft/2020-12/schema"
PROFILE["title"] = "Voltverk protection device v1"
INDEX = obj(dict(format=choice(FORMAT), version=dict(type="string", pattern=VERSION),
                 devices=dict(type="array", minItems=1, maxItems=MAX_ROWS, items=obj(dict(
                     id=dict(type="string", pattern=ID), file=TEXT, manufacturer=TEXT, order_code=TEXT, name=TEXT,
                     sha256=dict(type="string", pattern=r"^[0-9a-f]{64}$"))))))
INDEX["$schema"] = PROFILE["$schema"]


def check(value, rule, field):
    """Runtime checks use the same small JSON Schema subset we publish."""
    t = rule["type"]
    if t == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{field} må være et objekt.")
        extra = value.keys() - rule["properties"].keys()
        missing = set(rule["required"]) - value.keys()
        if extra or missing:
            raise ValueError(f"{field} har ukjente eller manglende felt: {', '.join(sorted(extra | missing))}")
        for key, child in value.items():
            check(child, rule["properties"][key], field + "." + key)
    elif t == "array":
        if not isinstance(value, list) or not rule["minItems"] <= len(value) <= rule["maxItems"]:
            raise ValueError(f"{field} har ugyldig antall verdier.")
        for i, item in enumerate(value):
            check(item, rule["items"], f"{field}[{i}]")
    elif t == "string":
        if (not isinstance(value, str) or not value.strip() or len(value) > rule.get("maxLength", 4096)
                or any((ord(c) < 32 and c not in "\n\t") or 0xD800 <= ord(c) <= 0xDFFF for c in value)
                or ("enum" in rule and value not in rule["enum"])
                or ("pattern" in rule and not re.fullmatch(rule["pattern"], value))):
            raise ValueError(f"Ugyldig tekst i {field}.")
    elif t == "boolean":
        if type(value) is not bool:
            raise ValueError(f"{field} må være sann eller usann.")
    elif (type(value) not in (float, int) or not 0 <= value <= 1e15 or not isfinite(value)
          or t == "integer" and type(value) is not int or "exclusiveMinimum" in rule and value <= 0):
        raise ValueError(f"Ugyldig tall i {field}.")


def validate_device(row):
    check(row, PROFILE, "Vern")
    d = row["data"]
    def require(test, message):
        if not test:
            raise ValueError(row["id"] + " · " + message)
    require(not row["id"].casefold().startswith("iec-"), "Reservert profil-ID.")
    require("https://" in d["equipment_ref"], "Produktet mangler en HTTPS-kilde.")
    require(d["poles"] <= 8, "Kontroller poltall.")
    require(("etim_class" in d) == ("etim_release" in d), "Oppgi både ETIM-klasse og utgave.")
    if "etim_class" in d:
        require(re.fullmatch(r"EC[0-9]{6}", d["etim_class"]), "Ugyldig ETIM-klasse.")
    if "gtin" in d:
        total = sum(int(digit) * (1 if i % 2 == 0 else 3) for i, digit in enumerate(reversed(d["gtin"])))
        require(total % 10 == 0, "Feil kontrollsiffer i GTIN.")
    for key in ("instantaneous_a", "thermal_setting_range_a", "magnetic_setting_range_a",
                "short_pickup_ir_range", "short_delay_range_s", "dc_voltage_range_v"):
        if key in d:
            require(d[key][0] <= d[key][1], "Ugyldig intervall for " + key)
    if any(k in d for k in ("curve_points", "curve_graphics", "instantaneous_a", "dc_trip_points", "protection_model")):
        require(d.get("curve_ref") and d.get("curve_conditions"), "Oppgi kurvekilde og prøvevilkår.")
    if "curve_points" in d:
        require("curve_time_kind" in d, "Skill mellom utløsertid og total brytetid.")
    for part in ([d] if "curve_points" in d else []) + d.get("curve_graphics", []):
        points = part.get("curve_points") or part["points"]
        require(len(points) >= 2 and all(lo <= hi for _, lo, hi in points)
                and all(p[0] < q[0] for p, q in zip(points, points[1:])), "Ugyldig strøm–tid-bånd.")
    for prefix in ("icn", "icn1", "icu"):
        if prefix + "_ka" in d:
            require(d.get(prefix + "_ref") and d.get(prefix + "_voltage")
                    and d.get(("icn" if prefix == "icn1" else prefix) + "_standard"),
                    "Bryteevne krever kilde, spenning og standard.")
    if "icu_ratings" in d:
        require(d.get("icu_ref") and d.get("icu_frequencies_hz")
                and all(v["min_v"] <= v["max_v"] for v in d["icu_ratings"]), "Ugyldige Icu-vilkår.")
    if row["kind"] == "rcd":
        require("residual_tests" in d and "curve_points" not in d, "Kontroller datagrunnlag for jordfeilbryter.")
    if "residual_tests" in d:
        require(d.get("residual_ref") and d.get("residual_ma") and d.get("residual_conditions"),
                "Jordfeilprøver krever IΔn, kilde og vilkår.")
        for p in d["residual_tests"]:
            require(p["outcome"] != "trip" or "upper_s" in p, "Jordfeilprøve mangler tidsgrense.")
    if "dc_trip_points" in d:
        labels = [p["label"].strip().casefold() for p in d["dc_trip_points"]]
        require(len(labels) == len(set(labels)), "Duplikate navn på DC-trinn.")
        require(d["operating_system"] == "DC" and d.get("dc_nominal_v"), "Kontroller likespenning.")
        if d.get("dc_settings_a"):
            require(d["rating"] in d["dc_settings_a"], "Ugyldig kanalinnstilling.")
    for p in d.get("dc_trip_points", []) + d.get("residual_tests", []):
        require(p.get("lower_s", 0) <= p.get("upper_s", 1e15), "Ugyldige tidsgrenser.")
    require(any(key in d for key in ("curve_points", "protection_model", "dc_trip_points", "residual_tests"))
            or d.get("characteristic") in ("B","C","D") and "60898" in str(d.get("icn_standard", "")),
            "Mangler tidsdata eller dokumentert grunnlag for standardprøver.")
    return row


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def decode(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplisert JSON-felt.")
        return result
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    except (RecursionError, UnicodeError, ValueError) as e:
        raise ValueError("Ugyldig JSON i vernbiblioteket.") from e


def filename(uid):
    # The prefix also avoids reserved filenames on Windows.
    return "devices/v-" + uid.replace(" ", "_") + ".json"


def describe(row, raw):
    return dict(id=row["id"], manufacturer=row["data"]["manufacturer"], order_code=row["data"]["order_code"],
                name=row["name"], file=filename(row["id"]), sha256=sha256(raw).hexdigest())


def validate_index(index):
    check(index, INDEX, "Indeks")
    for key in ("id", "file"):
        items = [r[key].casefold() for r in index["devices"]]
        if len(items) != len(set(items)):
            raise ValueError("Duplisert " + key + " i vernindeksen.")
    return index


def check_variants(rows):
    articles = {}
    for row in rows:
        d = row["data"]
        key = d["manufacturer"].strip().casefold(), d["order_code"].strip().casefold()
        seen = articles.setdefault(key, {})
        if seen:
            previous = next(iter(seen.values()))
            if (not d.get("dc_settings_a") or not d.get("dc_trip_points") or d["rating"] in seen
                    or any(d.get(k) != previous.get(k) for k in
                           ("operating_system", "poles", "dc_settings_a", "model", "dc_channels", "gtin"))):
                raise ValueError("Duplisert eller motstridende artikkel " + d["order_code"])
        seen[d["rating"]] = d


def create_files(rows, version):
    rows = list(rows)
    check_variants(rows)
    records, files = [], {}
    for row in sorted(rows, key=lambda r: r["id"]):
        validate_device(row)
        raw = encode(row)
        record = describe(row, raw)
        records.append(record)
        files[record["file"]] = raw
    index = validate_index(dict(format=FORMAT, version=version, devices=records))
    files["index.json"] = encode(index)
    files["device.schema.json"] = encode(PROFILE)
    files["index.schema.json"] = encode(INDEX)
    return files


def archive(files):
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as z:
        for name, raw in files.items():
            z.writestr(name, raw)
    return stream.getvalue()


def read_archive(raw):
    """Read data in memory only. Handle both a published ZIP and GitHub's single root directory."""
    if len(raw) > MAX_BYTES:
        raise ValueError("For stor katalogfil.")
    try:
        with ZipFile(BytesIO(raw)) as z:
            names = z.namelist()
            if (len(names) > MAX_ROWS + 32 or len(set(names)) != len(names)
                    or sum(i.file_size for i in z.infolist()) > MAX_BYTES
                    or any(i.compress_type not in (ZIP_STORED, ZIP_DEFLATED) or i.flag_bits & 1 for i in z.infolist())):
                raise ValueError("Ugyldig størrelse eller innhold i ZIP-filen.")
            roots = [n[:-10] for n in names if n == "index.json" or n.count("/") == 1 and n.endswith("/index.json")]
            if len(roots) != 1 or roots[0] in ("/", "../", "./"):
                raise ValueError("Mangler én entydig index.json i biblioteket.")
            prefix = roots[0]
            if any("\\" in n or n.startswith("/") or ".." in n.split("/") for n in names):
                raise ValueError("Ugyldig filsti i vernarkivet.")
            index = validate_index(decode(z.read(prefix + "index.json")))
            devices = {n for n in names if n.startswith(prefix + "devices/") and not n.endswith("/")}
            if devices != {prefix + r["file"] for r in index["devices"]}:
                raise ValueError("Filene under devices/ avviker fra indeksen.")
            rows = []
            for record in index["devices"]:
                path = prefix + record["file"]
                if record["file"] != filename(record["id"]) or z.getinfo(path).file_size > MAX_RECORD:
                    raise ValueError("Ugyldig vernfil.")
                content = z.read(path)
                if sha256(content).hexdigest() != record["sha256"]:
                    raise ValueError("Feil SHA-256 for " + record["id"])
                row = validate_device(decode(content))
                if describe(row, content) != record:
                    raise ValueError("Indeksen stemmer ikke med " + path)
                rows.append(row)
            check_variants(rows)
            return index, rows
    except (BadZipFile, KeyError, OSError, RuntimeError, EOFError) as e:
        raise ValueError("Vernpakken er skadet eller mangler filer.") from e


def main():
    parser = argparse.ArgumentParser(description="Kontroller vern eller bygg en fullstendig utgave fra devices/.")
    parser.add_argument("path", type=Path, help="En vernfil, en ZIP-fil eller katalogens rotmappe")
    parser.add_argument("--version", help="Ny utgave, for eksempel 2026.12.2")
    args = parser.parse_args()
    path = args.path
    if path.is_file():
        if path.suffix == ".zip":
            index, rows = read_archive(path.read_bytes())
            print(index["version"], len(rows), "vernprofiler")
        else:
            print(validate_device(decode(path.read_bytes()))["id"], "OK")
        return
    records, rows = [], []
    for file in sorted((path / "devices").glob("*.json")):
        if file.stat().st_size > MAX_RECORD:
            raise ValueError("For stor profil " + file.name)
        raw = file.read_bytes()
        row = validate_device(decode(raw))
        record = describe(row, raw)
        if file.name != Path(record["file"]).name:
            raise ValueError("Forventet filnavn " + record["file"])
        records.append(record)
        rows.append(row)
    check_variants(rows)
    records.sort(key=lambda r: r["id"])
    previous = path / "index.json"
    version = args.version or decode(previous.read_bytes())["version"]
    index = validate_index(dict(format=FORMAT, version=version, devices=records))
    if args.version:
        previous.write_bytes(encode(index))
        (path / "index.schema.json").write_bytes(encode(INDEX))
        (path / "device.schema.json").write_bytes(encode(PROFILE))
    elif decode(previous.read_bytes()) != index:
        raise ValueError("Oppdater index.json med --version.")
    print(version, len(records), "vernprofiler")


if __name__ == "__main__":
    main()
