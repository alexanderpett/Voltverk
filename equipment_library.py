"""Local equipment profiles and source-attributed views of protective-device data."""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tkinter import messagebox, ttk
from uuid import uuid4

from component_forms import SUGGESTIONS
from equipment_types import DRAW_TOOLS, NAMES as KINDS, gear_type, stored_gear_kind
from time_current import is_dc_profile
from manufacturer_curves import (
    ABB_PRODUCTS, ABB_CURVES, ABB_CERTIFICATE, ABB_SAMPLES, abb_s202_profiles, graphical_mcb_profiles,
)


PROTECTIVE_KINDS = {"breaker", "motor_protection", "rcd"}


class SourceText(tk.Text):
    """Read-only product details with links to the cited documents."""

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.tag_configure("source", underline=True, foreground="#216780")
        # A tag binding uses Tk's last hover position, which may be stale
        # after changing products. Resolve the link at the click instead.
        self.bind("<Button-1>", self._open_source)
        self.tag_bind("source", "<Enter>", lambda _: self.configure(cursor="hand2"))
        self.tag_bind("source", "<Leave>", lambda _: self.configure(cursor=""))

    def set_content(self, text):
        self.configure(state="normal", cursor="")
        self.delete("1.0", "end")
        start = 0
        for match in re.finditer(r"https?://[^\s<>]+", text):
            url = match.group().rstrip(").,;")
            self.insert("end", text[start:match.start()], ())
            self.insert("end", url, "source")
            start = match.start() + len(url)
        self.insert("end", text[start:], ())
        self.configure(state="disabled")

    def _open_source(self, event):
        index = self.index(f"@{event.x},{event.y}")
        if "source" not in self.tag_names(index):
            return
        # @x,y can return the nearest character for a click in the margin.
        box = self.bbox(index)
        if box:
            x, y, width, height = box
            if x <= event.x < x + width and y <= event.y < y + height:
                start, end = self.tag_prevrange("source", f"{index} + 1 char")
                webbrowser.open(self.get(start, end))


def _builtins():
    profiles = []
    for amps, char, poles in (
        (a, c, n)
        for a in (6, 10, 16, 20, 25, 32, 40, 50, 63)
        for c in ("B", "C")
        for n in (1, 3)
    ):
        series = f"S20{poles}-{char}{amps}"
        sku = f"2CDS25{poles}001R{amps:03d}{5 if char == 'B' else 4}"
        if series == "S201-B16":
            sku = "2CDS251001R1165"
        voltage = "230/400" if poles == 1 else "400"
        data = dict(
            manufacturer="ABB",
            characteristic=char,
            operating_system="AC",
            model=series,
            order_code=sku,
            icn_ka=6,
            icn_voltage=voltage + " V AC",
            icn_standard="EN 60898-1",
            icn_ref=ABB_CERTIFICATE,
            rating=amps,
            poles=poles,
            description=f"S200 · {poles}P · {char}",
            equipment_ref=ABB_PRODUCTS,
            curve_ref=f"ABB MCBs technical details, 1/7. {ABB_CURVES}",
            curve_conditions="AC, 30 °C. Termisk familiekurve for flere merkestrømmer, avlest ved kaldstart. Magnetisk terskel i AC.",
            curve_points=[
                [round(x * amps, 3), lo, hi] for x, lo, hi in ABB_SAMPLES[char]
            ],
            instantaneous_a=(
                [3 * amps, 5 * amps] if char == "B" else [5 * amps, 10 * amps]
            ),
        )
        profiles.append(
            {"id": "ABB-" + series, "kind": "breaker", "name": series, "data": data}
        )
    profiles.extend(graphical_mcb_profiles())
    profiles.extend(abb_s202_profiles())
    devices = [
        (
            "ups",
            "APC",
            "SRT3000XLI",
            "Smart-UPS SRT, 3 kVA / 2,7 kW, 230 V",
            "https://www.se.com/my/en/product/SRT3000XLI/smartups-srt-3kva-230v/",
            {},
        ),
        (
            "transformer",
            "Schneider Electric",
            "ABL6TS25U",
            "Styrestrømstransformator, 250 VA, 230/400 til 230 V",
            "https://www.se.com/uk/en/product/ABL6TS25U/voltage-transformer-230-400-v-1-x-230-v-250-va/",
            {"output_system": "AC1", "output_voltage": 230},
        ),
        (
            "contactor",
            "Schneider Electric",
            "LC1D09BD",
            "Trepolt AC-3, 9 A ved inntil 440 V. Spole 24 V DC.",
            "https://www.se.com/uk/en/product/LC1D09BD/tesys-d-contactor-3p3-no-ac3-440-v-9-a-24-v-dc-coil/",
            {"rating": 9, "poles": 3},
        ),
        (
            "vfd",
            "ABB",
            "ACS580-01-012A-4",
            "Vegghengt frekvensomformer, produkt-ID 3AUA0000204810",
            "https://www.abb.com/global/en/products/3aua0000204810",
            {},
        ),
        (
            "switch",
            "ABB",
            "OT40F3",
            "Trepolt lastskillebryter, 40 A (ABB Nord-Amerika)",
            "https://empower.abb.com/ecatalog/ec/EN_CA/p/1SCA104902R1001",
            {"rating": 40, "poles": 3, "device_class": "Lastskillebryter"},
        ),
    ]
    for kind, make, model, desc, source, values in devices:
        profiles.append(
            {
                "id": model,
                "kind": kind,
                "name": model,
                "data": dict(
                    values,
                    manufacturer=make,
                    model=model,
                    description=desc,
                    equipment_ref=source,
                ),
            }
        )
    from protective_catalog import additional_profiles

    profiles.extend(additional_profiles())
    return profiles


def bundled_devices():
    """Export only attributed producer data. User profiles and IEC overlays stay separate."""
    result = []
    for row in _builtins():
        if row["kind"] not in PROTECTIVE_KINDS:
            continue
        data = row["data"]
        if data.get("curve_points"):
            data.setdefault("curve_time_kind", "trip")
        elif data.get("curve_points") == []:
            del data["curve_points"]
        result.append(row)
    return result


def supplied_profiles(path=None):
    from vern_reference import reference_profiles
    from vern_store import current

    version, profiles = current(path)
    for row in profiles:
        row["catalogue_version"] = version
    other = [r for r in _builtins() if r["kind"] not in PROTECTIVE_KINDS]
    return [*profiles, *other, *reference_profiles()]


def checked_points(rows):
    parsed = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise ValueError("Angi strøm, nedre tid og øvre tid for hvert punkt.")
        try:
            a, lo, hi = (float(str(v).replace(",", ".")) for v in row)
        except (TypeError, ValueError):
            raise ValueError("Kurvepunktene må være tall.") from None
        if not all(math.isfinite(v) and v > 0 for v in (a, lo, hi)) or hi < lo:
            raise ValueError(
                "Kurvepunktene må være positive og ha øvre tid ≥ nedre tid."
            )
        if parsed and parsed[-1][0] >= a:
            raise ValueError("Angi strømpunktene i stigende rekkefølge.")
        parsed.append([a, lo, hi])
    return parsed


def validate_profile(profile):
    if profile.get("kind") not in KINDS or not str(profile.get("name", "")).strip():
        raise ValueError("Velg utstyrstype og oppgi navn på profilen.")
    data = profile.get("data", {})
    if not isinstance(data, dict):
        raise ValueError("Profilens data må være et objekt.")
    data = deepcopy(data)
    if data.get("curve_points"):
        data["curve_points"] = checked_points(data["curve_points"])
    if "curve_graphics" in data:
        graphics = data["curve_graphics"]
        if not isinstance(graphics, list):
            raise ValueError("Grafiske kurvedeler må oppgis som en liste.")
        for segment in graphics:
            if not isinstance(segment, dict) or not isinstance(segment.get("points"), list):
                raise ValueError("En grafisk kurvedel mangler avlesningspunkter.")
            segment["points"] = checked_points(segment["points"])
            if len(segment["points"]) < 2:
                raise ValueError("Hver grafisk kurvedel trenger minst to avlesningspunkter.")
    if "instantaneous_a" in data:
        values = data["instantaneous_a"]
        if not isinstance(values, (list, tuple)) or len(values) != 2:
            raise ValueError("Oppgi begge magnetiske terskler i ampere.")
        lower, upper = map(float, values)
        if not (0 < lower <= upper and math.isfinite(upper)):
            raise ValueError(
                "Magnetiske terskler må være positive og i stigende rekkefølge."
            )
        data["instantaneous_a"] = [lower, upper]
    if (data.get("instantaneous_a") or data.get("curve_points") or data.get("curve_graphics")) and not data.get(
        "curve_ref", ""
    ).strip():
        raise ValueError("Vernkurve og terskler trenger dokumentreferanse.")
    if "rating" in data:
        try:
            rating = float(data["rating"])
        except (ValueError, TypeError):
            raise ValueError("Merkestrømmen må være et positivt tall.") from None
        if not math.isfinite(rating) or rating <= 0:
            raise ValueError("Merkestrømmen må være et positivt tall.")
        data["rating"] = rating
    json.dumps(data, allow_nan=False)
    kind = stored_gear_kind(profile["kind"], data)
    if kind == "breaker" and gear_type(kind, data) == "motor_protection":
        kind = "motor_protection"
    return {
        "id": str(profile.get("id") or uuid4().hex),
        "kind": kind,
        "name": str(profile["name"]).strip(),
        "data": data,
    }


class Library:
    def __init__(self, path=None):
        from vern_store import database
        self.path = Path(path) if path else database()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._open()) as con, con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
            )

    def _open(self):
        return sqlite3.connect(self.path, timeout=3)

    def all(self):
        with closing(self._open()) as con, con:
            return supplied_profiles(self.path) + [
                json.loads(row[0])
                for row in con.execute("SELECT payload FROM profiles ORDER BY rowid")
            ]

    def save(self, profile):
        profile = validate_profile(profile)
        if any(x["id"] == profile["id"] for x in supplied_profiles(self.path)):
            raise ValueError("Lagre en egen kopi av katalogprofilen.")
        with closing(self._open()) as con, con:
            con.execute(
                "INSERT INTO profiles VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                (
                    profile["id"],
                    json.dumps(profile, ensure_ascii=False, allow_nan=False),
                ),
            )
        return profile

    def delete(self, key):
        with closing(self._open()) as con, con:
            return con.execute("DELETE FROM profiles WHERE id=?", (key,)).rowcount == 1


def pole_label(value):
    if value in (None, ""):
        return "Ukjent"
    try:
        n = float(str(value).strip().replace(",", "."))
        if n.is_integer() and n > 0:
            return str(int(n))
    except (TypeError, ValueError, OverflowError):
        pass
    return str(value).strip()


def characteristic(data):
    return str(
        data.get("characteristic")
        or data.get("trip_class")
        or data.get("trip_unit")
        or ""
    )


def device_class(row):
    data = row["data"]
    if row["kind"] in ("rcd", "motor_protection"):
        return KINDS[row["kind"]]
    if data.get("device_class"):
        variant = gear_type(row["kind"], data)
        if variant and variant != "breaker" and str(data["device_class"]).casefold() != "automatsikring dc":
            return DRAW_TOOLS[variant]
        return str(data["device_class"])
    if row["kind"] == "breaker":
        # A B/C/D curve alone does not distinguish an MCB from an RCBO.
        standards = " ".join(str(data.get(k) or "") for k in ("product_standard", "icn_standard"))
        if "61009-" in standards:
            return "Jordfeilautomat"
        if "60898-" in standards:
            return "Automatsikring"
    return KINDS.get(row["kind"], "Ukjent")


def profile_variant(row):
    return gear_type(row["kind"], {"device_class": device_class(row)})


def curve_bases(data):
    """Catalogue evidence types, independent of the currently selected installation."""
    from mcb_characteristic import test_points
    from protection_characteristics import setting_characteristic
    from time_current import positive, thermal_points

    if data.get("reference_family"):
        return ("IEC-referanse",)
    bases = []
    if data.get("dc_trip_points"):
        from vern_electronic import display_points
        if display_points(data, "DC"):
            bases.append("Elektronisk utkobling")
    source = str(data.get("curve_ref") or "").strip()
    if data.get("protection_model") and setting_characteristic(data) is not None:
        bases.append("Innstillingsmodell")
    if source and not data.get("curve_invalidated_by"):
        try:
            if len(thermal_points(data.get("curve_points"))) >= 2:
                bases.append("Produktkurve")
        except ValueError:
            pass
    if test_points(data):
        bases.append("Prøvepunkter I1–I5")
    def stamped(key):
        return bool(str(data.get(key) or "").strip())

    def valid_range(values):
        if not isinstance(values, (list, tuple)) or len(values) != 2:
            return False
        lo, hi = map(positive, values)
        return lo is not None and hi is not None and lo <= hi

    dc_point = stamped("trip_ref") and positive(data.get("trip_a")) and positive(data.get("trip_s"))
    ac_limit = (not data.get("bound_invalidated_by") and stamped("bound_ref") and stamped("bound_conditions")
                and positive(data.get("bound_t_s")) and valid_range((data.get("bound_i_min"), data.get("bound_i_max"))))
    if dc_point or ac_limit:
        bases.append("Dokumentert tidsgrense")
    zone = source and not data.get("curve_invalidated_by") and valid_range(data.get("instantaneous_a"))
    pickup = stamped("equipment_ref") and (positive(data.get("magnetic_setting_a"))
             or valid_range(data.get("magnetic_setting_range_a")) or valid_range(data.get("short_pickup_ir_range")))
    if data.get("residual_tests") and data.get("residual_ref"):
        bases.append("Jordfeilprøver")
    if zone or pickup:
        bases.append("Utløseterskler")
    if not bases:
        bases.append("Merkedata" if data.get("rating") and str(data.get("equipment_ref") or "").strip() else "Uavklart")
    return tuple(bases)


def test_time(point):
    def seconds(v):
        return format(v, ".10g").replace(".", ",") + " s"
    if point.lower_s is not None and point.lower_s == point.upper_s:
        return seconds(point.upper_s)
    times = []
    if point.lower_s is not None:
        times.append(("≥ " if point.lower_inclusive else "> ") + seconds(point.lower_s))
    if point.upper_s is not None:
        times.append(("≤ " if point.upper_inclusive else "< ") + seconds(point.upper_s))
    return " og ".join(times) or "Ukjent"


def curve_basis_text(data, *, include_points=True):
    from vern_reference import display_points as test_points
    bases = curve_bases(data)
    notes = {
        "IEC-referanse": "Standardens prøvegrenser. Total brytetid må dokumenteres for valgt produkt.",
        "Elektronisk utkobling": "Strøm og utkoblingstid for én kanal ved oppgitte vilkår. Kontroller strømforsyningen.",
        "Jordfeilprøver": "Prøvene gjelder differansestrøm. Kortslutning krever eget grunnlag.",
        "Innstillingsmodell": "Tilgjengelige tidsområder avhenger av vernets registrerte innstillinger.",
        "Produktkurve": "Produsentens tidsbånd er tilgjengelig mellom de registrerte strømpunktene.",
        "Prøvepunkter I1–I5": "Prøvepunktene angir resultat, tidsgrense og starttilstand ved bestemte prøvestrømmer.",
        "Utløseterskler": "En utløseterskel oppgir strømmen som aktiverer et trinn. Tiden trenger en egen kilde.",
        "Dokumentert tidsgrense": "Tidsgrensen gjelder det oppgitte punktet eller området med tilhørende vilkår.",
        "Merkedata": "Katalogen inneholder merkedata. En strøm–tid-karakteristikk for denne utførelsen mangler.",
        "Uavklart": "Dokumentert kurvegrunnlag mangler.",
    }
    lines = ["Kurvegrunnlag · " + " · ".join(bases), notes[bases[0]]]
    if data.get("curve_conditions"):
        lines.append(str(data["curve_conditions"]))
    if data.get("catalogue_version"):
        lines.append("Vernbibliotek " + str(data["catalogue_version"]))
    if data.get("residual_tests") and data.get("residual_ref"):
        lines.append("Jordfeilprøver · " + str(data.get("residual_conditions", "")))
        for item in data["residual_tests"]:
            if not isinstance(item, dict):
                continue
            outcome = "Skal holde" if item.get("outcome") == "no_trip" else "Skal løse ut"
            if item.get("lower_s") is not None:
                outcome += f" · ≥ {item['lower_s']} s"
            if item.get("upper_s") is not None:
                outcome += f" · ≤ {item['upper_s']} s"
            lines.append(f"{item.get('current_ma', '–')} mA · {outcome}".replace(".", ","))
    if data.get("curve_setting_a"):
        purpose = "Valgt kanalstrøm In" if data.get("dc_trip_points") else "Kurvens referanseinnstilling Ir"
        lines.append(f"{purpose} = {data['curve_setting_a']} A.")
    points = test_points(data)
    if points and include_points:
        lines.append("")
        for point in points:
            amps = ("> " if getattr(point, "above_threshold", False) else "") + format(point.current_a, ".10g").replace(".", ",")
            lines.append(f"{point.label} · {amps} A · {test_time(point)} · {point.outcome}\n   {point.condition}")
    for key in ("i2", "i5"):
        value, source = data.get(key + "_a"), str(data.get(key + "_ref") or "").strip()
        if value and source:
            lines.append(f"{key.upper()} · {value} A · Oppgitt strøm i prosjektets verndata.")
    refs = [data.get("residual_ref"), data.get("curve_ref"), *(p.reference for p in points), data.get("bound_ref"),
            data.get("trip_ref"), data.get("i2_ref"), data.get("i5_ref"), data.get("equipment_ref")]
    refs = list(dict.fromkeys(line.strip() for v in refs if v for line in str(v).splitlines() if line.strip()))
    if refs:
        lines.extend(("", "Kilder", *refs))
    return "\n".join(lines)


def facet_value(row, key):
    data = row["data"]
    if key == "device_class":
        return device_class(row)
    if key == "basis":
        return curve_bases(data)[0] if row["kind"] in PROTECTIVE_KINDS else "–"
    if key == "make":
        return str(data.get("manufacturer") or "Ukjent")
    if key == "poles":
        return pole_label(data.get("poles"))
    if key == "rating":
        value = data.get("rating")
        return f"{value:g}".replace(".", ",") if isinstance(value, (float, int)) else "Ukjent"
    if key == "curve":
        return characteristic(data) or "Ukjent"
    return str(data.get(key) or "Ukjent")


def filter_profiles(
    rows, *, kind=None, make="", model="", rating="", poles="", curve="",
    device_class="", trip_unit="", basis=""
):
    if rating.strip() and rating not in ("Alle", "Ukjent"):
        try:
            amps = float(rating.replace(",", "."))
        except ValueError:
            return []
    else:
        amps = None
    return [
        p
        for p in rows
        if (not kind or kind == p["kind"])
        and (make == "Alle" or make.casefold() in str(p["data"].get("manufacturer", "")).casefold())
        and model.casefold()
        in (
            p["name"]
            + " "
            + str(p["data"].get("model", ""))
            + " "
            + str(p["data"].get("order_code", ""))
        ).casefold()
        and (
            poles in ("", "Alle")
            or pole_label(p["data"].get("poles")) == pole_label(poles)
        )
        and (
            curve in ("", "Alle")
            or (characteristic(p["data"]) or "Ukjent").casefold() == curve.casefold()
        )
        and (amps is None or p["data"].get("rating") == amps)
        and (rating != "Ukjent" or p["data"].get("rating") is None)
        and (device_class in ("", "Alle") or facet_value(p, "device_class") == device_class)
        and (basis in ("", "Alle") or p["kind"] in PROTECTIVE_KINDS and basis in curve_bases(p["data"]))
        and (trip_unit in ("", "Alle") or facet_value(p, "trip_unit") == trip_unit)
    ]


def draw_curve(canvas, data, load_a=None, compare=None, context=None):
    from time_current import draw_chart

    ctx = context or {"load_a": load_a}
    motor = next(iter(ctx.get("motors", [])), None)
    return draw_chart(canvas, data, ctx, compare=compare, motor=motor)


def _profile_editor(master, row, fixed_kind=None):
    from field_guidance import guided_input
    win = tk.Toplevel(master)
    win.title("Utstyrsprofil")
    win.transient(master.winfo_toplevel())
    from native_layout import ScrollableForm, place_dialog
    place_dialog(win, master, (780, 670), (480, 410))
    bar = ttk.Frame(win, padding=(10, 4, 10, 10))
    bar.pack(side="bottom", fill="x")
    book = ttk.Notebook(win)
    book.pack(fill="both", expand=True, padx=10, pady=8)
    main_view, technical_view, curve_view = [ScrollableForm(book) for _ in range(3)]
    main, technical, curve = main_view.content, technical_view.content, curve_view.content
    for panel in (main, technical, curve):
        panel.configure(padding=8)
    extra = ttk.Frame(book, padding=10)
    book.add(main_view, text="Utstyr")
    book.add(technical_view, text="Tekniske data")
    book.add(curve_view, text="Vernkurve")
    book.add(extra, text="Avanserte data")
    values = {}

    def entry(panel, key, label, initial):
        ttk.Label(panel, text=label).pack(anchor="w", pady=(3, 0))
        var = tk.StringVar(panel, value=initial)
        values[key] = var
        hints = {
            "name": ("Gjenkjennelig profilnavn", "Bruk et navn som skiller denne utførelsen fra andre i produktbiblioteket."),
            "mag_lo": ("Nedre verdi i A", "Bruk minste momentanutløsestrøm ved valgt innstilling fra produsentens datablad."),
            "mag_hi": ("Øvre verdi i A", "Bruk største momentanutløsestrøm ved valgt innstilling fra produsentens datablad."),
        }
        prompt, hint = hints.get(key, (None, None))
        guided_input(panel, var, key, label=label, hint=hint, prompt=prompt, data=data,
                     suggestions=SUGGESTIONS.get(key, ()), numeric=key in ("mag_lo", "mag_hi", "rating")).pack(fill="x")

    data = deepcopy(row["data"])
    ttk.Label(main, text="Type").pack(anchor="w")
    kind = tk.StringVar(main, value=KINDS.get(row["kind"], "Last"))
    ttk.Combobox(
        main,
        values=list(KINDS.values()),
        textvariable=kind,
        state="disabled" if fixed_kind else "readonly",
    ).pack(fill="x")
    entry(main, "name", "Profilnavn", row["name"])
    editable = {
        "manufacturer": "Fabrikat",
        "model": "Modell",
        "description": "Beskrivelse",
        "equipment_ref": "Datablad / dokumentreferanse",
        "rating": "Merkestrøm (A)",
    }
    for key, label in editable.items():
        entry(main, key, label, data.get(key, ""))
    from inspector import (
        AC_BREAKER,
        CAPACITY,
        CONVERTER,
        DC_TRIP,
        FEEDTHROUGH,
        LOAD,
        META,
        PF,
        PROTECTION,
        RCD_DATA,
        SYSTEM,
        TRIP_SETTING,
        VOLTAGE,
        Field,
    )

    typed = {
        "source": (SYSTEM, VOLTAGE),
        "board": (CAPACITY, SYSTEM, VOLTAGE),
        "breaker": (Field("device_class", "Bryterklasse"), *TRIP_SETTING, *RCD_DATA,
                    *PROTECTION, *AC_BREAKER, *DC_TRIP),
        "rcd": RCD_DATA,
        "motor_protection": (*TRIP_SETTING, *PROTECTION, *AC_BREAKER, *DC_TRIP),
        "motor": (
            LOAD,
            PF,
            Field("ex_te_s", "Motorens tE (s)", positive=True),
            Field("ex_ia_in", "Merkeskilt IA/In", positive=True),
            Field("ex_motor_ref", "Motorskilt / sertifikat"),
        ),
        "load": (LOAD, PF),
        "lamp": (LOAD, PF),
        "socket": (LOAD, PF),
        "junction_box": (
            Field("terminals", "Rekkeklemmer"),
            Field("enclosure", "Kapsling / IP-grad"),
            Field("glands", "Kabelinnføringer"),
        ),
    }
    for conv in ("vfd", "transformer", "ups", "inverter"):
        typed[conv] = CONVERTER
    typed_data = deepcopy(data)
    if not data.get("device_class") and profile_variant(row) in ("mcb", "rcbo"):
        typed_data["device_class"] = device_class(row)

    def residual_applicable(category):
        if gear_type("breaker", {"device_class": category}) in ("rcbo", "rcd"):
            return True
        return category == str(data.get("device_class") or "") and any(k in data for k in ("rcd_type", "residual_ma"))

    active_fields = {}
    technical.columnconfigure(1, weight=1)

    def type_fields(*_):
        current_kind = next(k for k, v in KINDS.items() if v == kind.get())
        for key, (spec, var) in active_fields.items():
            typed_data[key] = var.get()
        active_fields.clear()
        for widget in technical.winfo_children():
            widget.destroy()
        common = tuple(
            f for f in META if f.key in ("ex_type", "certificate", "ex_marking")
        )
        residual_controls = []
        for idx, f in enumerate((*typed.get(current_kind, FEEDTHROUGH), *common)):
            label = ttk.Label(technical, text=f.label, wraplength=225)
            label.grid(row=idx, column=0, sticky="w", pady=2)
            var = tk.StringVar(technical, value=f.display(typed_data.get(f.key)))
            widget = guided_input(
                technical, var, f.key, label=f.label, numeric=f.numeric,
                choices=[display for _, display in f.choices] if f.choices else None,
                kind=current_kind, data=typed_data, suggestions=SUGGESTIONS.get(f.key, ()),
            )
            widget.grid(row=idx, column=1, sticky="ew", pady=2)
            active_fields[f.key] = (f, var)
            if f in RCD_DATA:
                residual_controls.extend((label, widget))
        if current_kind == "breaker":
            category = active_fields["device_class"][1]

            def show_residual(*_):
                has_residual = residual_applicable(category.get())
                for control in residual_controls:
                    control.grid() if has_residual else control.grid_remove()

            category.trace_add("write", show_residual)
            show_residual()
        technical_view.bind_fields()

    type_fields()
    kind.trace_add("write", type_fields)
    entry(curve, "curve_ref", "Kurvekilde, utgave og side", data.get("curve_ref", ""))
    entry(
        curve,
        "curve_conditions",
        "Tilstand / temperatur / innstillinger",
        data.get("curve_conditions", ""),
    )
    bounds = data.get("instantaneous_a", ["", ""])
    entry(curve, "mag_lo", "Magnetisk terskel, nedre (A)", bounds[0])
    entry(curve, "mag_hi", "Magnetisk terskel, øvre (A)", bounds[1])
    ttk.Label(
        curve, text="Kurvepunkter per linje · strøm (A) ; nedre tid (s) ; øvre tid (s)"
    ).pack(anchor="w", pady=(8, 3))
    points = tk.Text(curve, height=6, width=38)
    points.pack(fill="both", expand=True)
    points.insert(
        "1.0",
        "\n".join(
            "; ".join(f"{v:g}" for v in vals) for vals in data.get("curve_points", [])
        ),
    )
    ttk.Label(extra, text="Komponentens øvrige data (JSON)").pack(anchor="w")
    fields = tk.Text(extra, wrap="none", height=8, width=35)
    fields.pack(fill="both", expand=True)
    own = set(editable) | {
        "curve_ref",
        "curve_conditions",
        "curve_points",
        "instantaneous_a",
    }
    own.update(f.key for fields_for_kind in typed.values() for f in fields_for_kind)
    if row["kind"] != "breaker":
        own.discard("device_class")
    if row["kind"] not in ("rcd", "breaker"):
        own.difference_update(("rcd_type", "residual_ma"))
    own.update(f.key for f in FEEDTHROUGH)
    own.update(("ex_type", "certificate", "ex_marking"))
    fields.insert(
        "1.0",
        json.dumps(
            {k: v for k, v in data.items() if k not in own},
            ensure_ascii=False,
            indent=2,
        ),
    )
    result = []

    def apply():
        try:
            other = json.loads(fields.get("1.0", "end-1c").strip() or "{}")
            if not isinstance(other, dict) or set(other) & own:
                raise ValueError("Angi kun øvrige egenskaper som et JSON-objekt.")
            for key in (*editable, "curve_ref", "curve_conditions"):
                val = values[key].get().strip()
                if val:
                    other[key] = (
                        float(val.replace(",", ".")) if key == "rating" else val
                    )
            for key, (field, variable) in active_fields.items():
                if field in RCD_DATA and "device_class" in active_fields:
                    category = active_fields["device_class"][1].get()
                    if not residual_applicable(category):
                        continue
                val = field.read(variable.get())
                if val is not None:
                    other[key] = val
            lines = points.get("1.0", "end-1c").strip()
            if lines:
                other["curve_points"] = checked_points(
                    [ln.split(";") for ln in lines.splitlines() if ln.strip()]
                )
            lo, hi = (values[k].get().strip() for k in ("mag_lo", "mag_hi"))
            if lo or hi:
                other["instantaneous_a"] = [
                    float(v.replace(",", ".")) for v in (lo, hi)
                ]
            result.append(
                validate_profile(
                    {
                        "id": row.get("id"),
                        "kind": next(k for k, v in KINDS.items() if v == kind.get()),
                        "name": values["name"].get(),
                        "data": other,
                    }
                )
            )
        except (ValueError, TypeError, StopIteration) as e:
            messagebox.showerror("Utstyrsprofil", str(e), parent=win)
            return
        win.destroy()

    main_view.bind_fields()
    curve_view.bind_fields()
    ttk.Button(bar, text="Lagre i bibliotek", command=apply).pack(side="right")
    ttk.Button(bar, text="Avbryt", command=win.destroy).pack(side="right", padx=5)
    win.grab_set()
    win.wait_window()
    if master.winfo_exists():
        master.grab_set()
    return result[0] if result else None


class EquipmentDialog:
    def __init__(self, master, library, kind, initial, load_a, select, project=None):
        self.lib = library
        self.kind = kind
        self.initial = initial
        self.load = load_a
        self.project_result = None
        self.staged_project = None
        self.staged_screen = None
        self.staged_id = None
        self._filtering = True
        self.context = self.screening = None
        self.time_caption = "Kortslutning ved kursende"
        self.catalogue = []
        self.facet_widgets = {}
        self._pending_candidates = set()
        self.study_legend = ""
        self._screening_timer = self._screening_worker = self._executor = None
        self._catalogue_revision = 0
        self.installed_row = None
        if (
            project is not None
            and initial is not None
            and kind in PROTECTIVE_KINDS
        ):
            from protection_picker import Screening

            self.screening = Screening(project, initial)
            self.context = self.screening.context
            self.installed_row = dict(
                id="@installed:" + initial["id"],
                installed=True,
                kind=kind,
                name="Montert · "
                + str(initial["data"].get("model") or initial["name"]),
                data=initial["data"],
            )
        self.select = select
        self.pinned = None
        self.result = None
        self.rows = {}
        self.win = win = tk.Toplevel(master)
        win.bind("<Destroy>", self._close_screening, add="+")
        win.title(
            "Vernvalg"
            if kind in PROTECTIVE_KINDS
            else "Utstyrsbibliotek"
        )
        win.transient(master.winfo_toplevel())
        is_protective = kind in PROTECTIVE_KINDS
        from native_layout import place_dialog
        place_dialog(win, master, (1220 if is_protective else 980, 700), (680, 440))
        from native_layout import filter_grid, ui_font, wrap_at_width
        self.fit_filter = tk.StringVar(win, "Alle")
        if self.screening:
            title = ttk.Frame(win, padding=(12, 9, 12, 0))
            title.pack(fill="x")
            ttk.Label(title, text=initial["data"].get("tag") or initial["name"],
                      font=("TkDefaultFont", 13, "bold")).pack(side="left")
            ttk.Label(title, text="Egnethet").pack(side="left", padx=(18, 4))
            fit = ttk.Combobox(title, textvariable=self.fit_filter, state="readonly", width=18,
                               values=("Alle", "Innen viste krav", "Uavklart", "Bekreft kobling", "Indikasjon", "Avvik"))
            fit.pack(side="left")
            fit.bind("<<ComboboxSelected>>", lambda _event: self._show_fit_rows())
            ttk.Label(title, text="Driftsscenario · " + self.context["scenario"]).pack(side="right")
            self.criteria = ttk.Label(win, text=self.screening.criteria_summary(), padding=(12, 4))
            self.criteria.pack(anchor="w")
            wrap_at_width(self.criteria, win, allowance=26)
        filters = ttk.Frame(win, padding=(10, 4, 10, 8))
        filters.pack(fill="x")
        self.filters = {}
        if is_protective:
            filter_columns = [
                ("device_class", "Bryterklasse"), ("make", "Fabrikat"), ("trip_unit", "Utløserenhet"),
                ("curve", "Karakteristikk / klasse"), ("poles", "Poltall"), ("rating", "Merkestrøm In (A)"),
                ("basis", "Kurvegrunnlag"), ("model", "Modell / artikkelnummer"),
            ]
        else:
            filter_columns = [("kind", "Type"), ("make", "Fabrikat"), ("rating", "In (A)"),
                              ("model", "Modell / artikkelnummer")]
            if not kind:
                filter_columns.extend([("poles", "Poltall"), ("curve", "Karakteristikk / klasse"), ("basis", "Kurvegrunnlag")])
        controls = []
        for key, label in filter_columns:
            caption = ttk.Label(filters, text=label)
            v = tk.StringVar(filters)
            if key == "kind":
                v.set(KINDS.get(kind, "Alle"))
                widget = ttk.Combobox(filters, textvariable=v, values=["Alle", *KINDS.values()],
                                      state="disabled" if kind else "readonly")
            elif key == "model":
                from field_guidance import guided_input
                widget = guided_input(filters, v, "filter_model", width=15, prompt="Søk i navn og nummer",
                                      hint="Skriv hele eller deler av modellbetegnelsen, produktnavnet eller artikkelnummeret.")
            elif key == "device_class" and initial and profile_variant(initial) != "breaker":
                v.set(device_class(initial))
                widget = ttk.Combobox(filters, textvariable=v, width=13, state="readonly")
                self.facet_widgets[key] = widget
            else:
                v.set(pole_label(initial["data"]["poles"]) if key == "poles" and initial
                      and initial["data"].get("poles") else "Alle")
                widget = ttk.Combobox(filters, textvariable=v, width=13, values=("Alle",), state="readonly")
                self.facet_widgets[key] = widget
            controls.append((caption, widget))
            self.filters[key] = v
            v.trace_add("write", lambda *_: self.refresh() if not self._filtering else None)
        minimum = max(112, max(ui_font(filters).measure(label) for _, label in filter_columns) + 12)
        filter_grid(filters, controls, len(controls), minimum)
        bar = ttk.Frame(win, padding=10)
        bar.pack(side="bottom", fill="x")
        self.pages = None
        self.basis_view = None
        self.basis_description = ""
        self.test_items = {}
        self.shows_basis = is_protective or not kind
        if self.screening:
            self.pages = ttk.Notebook(win)
            self.pages.pack(fill="both", expand=True, padx=10)
            left = ttk.Frame(self.pages)
            right = ttk.Frame(self.pages, padding=6)
            self.pages.add(left, text="Vernliste")
            self.pages.add(right, text="Verndata og kurve")
            basis_page = ttk.Frame(self.pages, padding=8)
            self.pages.add(basis_page, text="Kurvegrunnlag og prøvepunkter")
            self.basis_title = ttk.Label(basis_page, font=("TkDefaultFont", 12, "bold"))
            self.basis_title.pack(fill="x", pady=(0, 8))
            self.test_table = ttk.Treeview(basis_page, columns=("point", "amps", "time", "outcome", "condition"),
                                           show="headings", selectmode="browse", height=5)
            for key, label, width in (("point", "Punkt", 45), ("amps", "Prøvestrøm", 84),
                                      ("time", "Tid", 130), ("outcome", "Prøveresultat", 145),
                                      ("condition", "Prøvetilstand", 360)):
                self.test_table.heading(key, text=label)
                self.test_table.column(key, width=width, minwidth=min(width, 78), stretch=key in ("outcome", "condition"))
            self.test_table.pack(fill="x", pady=(0, 5))
            self.test_table.bind("<<TreeviewSelect>>", self.show_test_details)
            information = ttk.Frame(basis_page)
            information.pack(fill="both", expand=True)
            self.basis_view = SourceText(information, wrap="word", width=50, height=4, relief="flat", padx=6, pady=5)
            scroll = ttk.Scrollbar(information, command=self.basis_view.yview)
            self.basis_view.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            self.basis_view.pack(fill="both", expand=True)
            self.pages.bind("<<NotebookTabChanged>>", lambda _: self.details() if hasattr(self, "info") else None)
        else:
            panes = ttk.Panedwindow(win, orient="horizontal")
            panes.pack(fill="both", expand=True, padx=10)
            left = ttk.Frame(panes)
            right = ttk.Frame(panes, padding=(8, 0, 0, 0))
            panes.add(left, weight=1)
            panes.add(right, weight=1)
        columns = [("make", "Fabrikat", 88), ("amp", "In (A)", 54)]
        if self.screening:
            columns = [
                ("make", "Fabrikat", 82), ("class", "Bryterklasse", 95),
                ("unit", "Utløser / kar.", 92), ("poles", "Poler", 43), ("amp", "In (A)", 55),
                ("drift", "IB / In, Ir", 92), ("overload", "Overlastvern", 98), ("motor", "Start", 100), ("time", "Kortsl. ved ende", 109),
                ("breaking", "Bryteevne", 107),
            ]
        if self.screening:
            columns.insert(0, ("fit", "Egnethet", 105))
        if self.shows_basis:
            columns.insert(1, ("basis", "Kurvegrunnlag", 136))
        self.tree = ttk.Treeview(
            left, columns=[c[0] for c in columns], selectmode="browse", height=10
        )
        for key, label, width in [("#0", "Modell", 240 if self.screening else 160), *columns]:
            self.tree.heading(key, text=label)
            minimum = max(min(width, 75), ui_font(self.tree, "Treeview.Heading").measure(label) + 14)
            self.tree.column(key, width=max(width, minimum), minwidth=minimum, stretch=True)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        hb = ttk.Scrollbar(left, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=hb.set)
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        hb.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.details())
        self.tree.tag_configure("tinted", background="#edf3f6")
        self.tree.tag_configure("mounted", foreground="#21475a", font=("TkDefaultFont", 9, "bold"))
        self.tree.bind("<Double-1>", lambda _: self.use() if select else self.edit())
        self.head = ttk.Label(right, font=("TkDefaultFont", 13, "bold"))
        self.head.pack(anchor="w")
        wrap_at_width(self.head, right, allowance=18)
        self.canvas = tk.Canvas(
            right,
            width=370,
            height=225,
            background="#fff",
            highlightthickness=1,
            highlightbackground="#d1dbdf",
        )
        self.canvas.pack(fill="both", expand=True, pady=(5, 0))
        self.canvas.bind("<Configure>", lambda _: self.plot())
        self.legend = ttk.Label(
            right,
            text="",
            foreground="#506871",
        )
        self.legend.pack(anchor="w", pady=(3, 5))
        wrap_at_width(self.legend, right, allowance=20)
        self.pin_button = ttk.Button(
            right, text="Fest kurve for sammenligning", command=self.pin
        )
        self.detail_mode = tk.StringVar(win, value="Alle kriterier")
        if self.screening:
            detail_bar = ttk.Frame(right)
            detail_bar.pack(fill="x", pady=(0, 3))
            ttk.Label(detail_bar, text="Detaljer").pack(side="left", padx=(0, 4))
            mode = ttk.Combobox(
                detail_bar,
                textvariable=self.detail_mode,
                state="readonly",
                values=(
                    "Alle kriterier",
                    "Egnethet",
                    self.time_caption,
                    "Registrert tidsgrunnlag",
                    "Motorstart",
                    "Dimensjonerende strøm IB",
                    "Overlastbeskyttelse",
                    "Bryteevne",
                    "Produktdata",
                ),
            )
            mode.pack(side="left", expand=True, fill="x")
            mode.bind("<<ComboboxSelected>>", lambda _: self.details())
            self.tree.bind("<ButtonRelease-1>", self._criterion_clicked)
        information = ttk.Frame(right)
        information.pack(fill="x")
        self.info = SourceText(
            information,
            height=6,
            width=35,
            wrap="word",
            background="#f5f6f6",
            relief="flat",
            padx=6,
            pady=3,
        )
        scroller = ttk.Scrollbar(
            information, orient="vertical", command=self.info.yview
        )
        self.info.configure(yscrollcommand=scroller.set)
        scroller.pack(side="right", fill="y")
        self.info.pack(side="left", fill="both", expand=True)
        if self.screening:
            self.counter = tk.StringVar(bar)
            ttk.Label(bar, textvariable=self.counter).pack(side="left", padx=(0, 5))
            ttk.Button(bar, text="Nullstill filtre", command=self.reset_filters).pack(side="left", padx=3)
            more = ttk.Menubutton(bar, text="Bibliotek")
            menu = tk.Menu(more, tearoff=False)
            for label, cmd in (("Ny profil", self.create), ("Rediger / kopier", self.edit),
                               ("Slett", self.delete), ("Lagre fra markering", self.capture)):
                menu.add_command(label=label, command=cmd)
            more.configure(menu=menu)
            more.pack(side="left")
        else:
            for label, cmd in (("Ny profil", self.create), ("Rediger / kopier", self.edit), ("Slett", self.delete)):
                ttk.Button(bar, text=label, command=cmd).pack(side="left", padx=2)
            if initial:
                ttk.Button(bar, text="Lagre fra markering", command=self.capture).pack(side="left", padx=2)
        ttk.Button(bar, text="Avbryt" if select else "Lukk", command=win.destroy).pack(side="right")
        self.use_button = self.study_button = None
        if select:
            self.use_button = ttk.Button(bar, text="Velg", command=self.use)
            self.use_button.pack(side="right", padx=5)
        if self.screening:
            self.study_button = ttk.Button(bar, text="Sammenlign og juster…", command=self.coordinate)
            self.study_button.pack(side="right", padx=3)
        win.bind("<Escape>", lambda _: win.destroy())
        self.tree.bind("<Return>", lambda _: self.use() if select else self.edit())
        self._filtering = False
        self.reload_catalogue()
        win.grab_set()

    def show_test_details(self, _event=None):
        selected = self.test_table.selection()
        point = self.test_items.get(selected[0]) if selected else None
        text = self.basis_description
        if point:
            text = f"{point.label} · {point.outcome} · {test_time(point)}\n{point.condition}\n{point.reference}\n\n" + text
        self.basis_view.set_content(text)

    def _criterion_clicked(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        selected = self.tree.identify_column(event.x)
        index = int(selected.removeprefix("#")) - 1
        if index < 0:
            return
        column = self.tree["columns"][index]
        if column == "basis":
            self.pages.select(2)
            self.details()
            return
        field = {"fit": "Egnethet", "time": self.time_caption, "motor": "Motorstart", "drift": "Dimensjonerende strøm IB",
                 "breaking": "Bryteevne", "overload": "Overlastbeskyttelse"}.get(column)
        if field:
            self.detail_mode.set(field)
            self.pages.select(1)
            self.details()

    def current(self):
        sel = self.tree.selection()
        return self.rows.get(sel[0]) if sel else None

    def reload_catalogue(self, focus=None):
        self._catalogue_revision += 1
        self.catalogue = self.lib.all()
        # Normalise older local profiles that predate a separate RCD / motor kind.
        for profile in self.catalogue:
            if profile["kind"] == "breaker":
                variant = gear_type("breaker", profile["data"])
                if variant in ("rcd", "motor_protection"):
                    profile["kind"] = variant
        if self.installed_row:
            self.catalogue.insert(0, self.installed_row)
        if self.screening:
            self.screening.set_catalogue([p for p in self.catalogue if not p.get("installed")])
            self.installed_row["data"] = {**self.initial["data"], **self.screening.installed_curve}
        self.refresh(focus)

    def reset_filters(self):
        self.fit_filter.set("Alle")
        self._filtering = True
        try:
            for key, variable in self.filters.items():
                if key != "kind":
                    variable.set("" if key == "model" else "Alle")
        finally:
            self._filtering = False
        self.refresh()

    def refresh(self, focus=None):
        from protection_picker import PENDING_TIME

        self._stop_screening_timer()
        self._pending_candidates.clear()
        old = self.current()
        kind = self.kind
        if "kind" in self.filters:
            kind = next((k for k, v in KINDS.items() if v == self.filters["kind"].get()), None)
        if self.screening:
            matching = [row for row in self.catalogue if row["kind"] in PROTECTIVE_KINDS]
        else:
            matching = [row for row in self.catalogue if kind is None or row["kind"] == kind]
        self._filtering = True
        try:
            # Each choice narrows the options to its right. A class or make change
            # clears only later selections that no longer exist in that catalogue slice.
            for key, widget in self.facet_widgets.items():
                values = ({basis for row in matching if row["kind"] in PROTECTIVE_KINDS
                           for basis in curve_bases(row["data"])} if key == "basis" else
                          {facet_value(row, key) for row in matching})
                if key == "device_class" and self.initial and profile_variant(self.initial) != "breaker":
                    values.add(device_class(self.initial))
                if key in ("rating", "poles"):
                    def numeric_key(v):
                        try:
                            return (0, float(v.replace(",", ".")), v)
                        except ValueError:
                            return (1, 0, v)
                    options = sorted(values, key=numeric_key)
                else:
                    options = sorted(values, key=str.casefold)
                widget.configure(values=("Alle", *options))
                val = self.filters[key].get()
                if val not in values and val != "Alle":
                    self.filters[key].set("Alle")
                elif val != "Alle":
                    matching = (filter_profiles(matching, basis=val) if key == "basis" else
                                [row for row in matching if facet_value(row, key) == val])
        finally:
            self._filtering = False
        rows = filter_profiles(matching, model=self.filters["model"].get())
        self.tree.delete(*self.rows)
        self.rows = {r["id"]: r for r in rows}
        for index, r in enumerate(rows):
            d = r["data"]
            scores = (
                [v.label for v in self.screening.assess_with_overload(r, full=False)]
                if self.screening
                else []
            )
            if scores and scores[0] == PENDING_TIME:
                self._pending_candidates.add(r["id"])
            if self.screening:
                score_time, score_motor, score_load, score_overload = scores
                breaking = self.screening.breaking(r)
                fit = self.screening.suitability(r, self.screening.assess_with_overload(r, full=False), breaking)
                capacity = breaking.label
                values = (fit.label, d.get("manufacturer", "—"), device_class(r), d.get("trip_unit") or characteristic(d) or "—",
                          pole_label(d.get("poles")), facet_value(r, "rating"), score_load, score_overload, score_motor, score_time, capacity)
            else:
                values = (d.get("manufacturer", ""), d.get("rating", ""))
            if self.shows_basis:
                values = (values[0], facet_value(r, "basis"), *values[1:])
            tags = ("mounted",) if r.get("installed") else (("tinted",) if index % 2 else ())
            self.tree.insert("", "end", iid=r["id"], text=r["name"], values=values, tags=tags)
        if self.screening:
            self.counter.set(f"{len(rows)} treff")
        selected_id = (self.installed_row or {}).get("id") or (self.initial or {}).get(
            "data", {}
        ).get("equipment_profile_id")
        want = focus or (old and old["id"]) or selected_id
        if rows:
            self.tree.selection_set(want if want in self.rows else rows[0]["id"])
        self._show_fit_rows()
        self.details()
        if self._pending_candidates or self._screening_worker:
            self._screening_timer = self.win.after(10, self._screen_next)

    def _show_fit_rows(self):
        if not self.screening:
            return
        wanted = self.fit_filter.get()
        shown = [uid for uid in self.rows if wanted == "Alle" or self.tree.set(uid, "fit") == wanted]
        if wanted != "Alle" or len(self.tree.get_children()) != len(shown):
            self.tree.set_children("", *shown)
        if self.tree.selection() and self.tree.selection()[0] not in shown:
            self.tree.selection_remove(*self.tree.selection())
        if shown and not self.tree.selection():
            self.tree.selection_set(shown[0])
        count = f"{len(shown)} av {len(self.rows)} treff" if wanted != "Alle" else f"{len(shown)} treff"
        if len(shown) == 1 and self.rows[shown[0]].get("installed"):
            count = "Ingen katalogtreff"
        if wanted != "Alle" and self._pending_candidates:
            count += f" · beregner {len(self._pending_candidates)}"
        self.counter.set(count)

    def _stop_screening_timer(self):
        if self._screening_timer is not None:
            self.win.after_cancel(self._screening_timer)
            self._screening_timer = None

    def _close_screening(self, event):
        if event.widget is not self.win:
            return
        self._stop_screening_timer()
        self._pending_candidates.clear()
        if self._executor:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None

    def _screen_next(self):
        from protection_picker import Result

        self._screening_timer = None
        if self._screening_worker:
            revision, future = self._screening_worker
            if not future.done():
                self._screening_timer = self.win.after(20, self._screen_next)
                return
            self._screening_worker = None
            if revision == self._catalogue_revision:
                changed = set()
                for ident, results in future.result():
                    if ident not in self._pending_candidates:
                        continue
                    self.screening.cache[ident] = results
                    self._pending_candidates.discard(ident)
                    self.tree.set(ident, "time", results[0].label)
                    self.tree.set(ident, "overload", results[3].label)
                    r = self.rows[ident]
                    self.tree.set(ident, "fit", self.screening.suitability(r, results, self.screening.breaking(r)).label)
                    changed.add(ident)
                if self.fit_filter.get() != "Alle":
                    self._show_fit_rows()
                if changed.intersection(self.tree.selection()):
                    self.details()
        if not self._pending_candidates:
            return
        # A bounded batch amortizes Tk timer latency; the selection and viewport have priority.
        rows = self.tree.get_children()
        first, last = self.tree.yview()
        visible = rows[int(len(rows) * first) : math.ceil(len(rows) * last)]
        ordered = dict.fromkeys((*self.tree.selection(), *visible, *self.rows))
        batch = [(i, self.rows[i], self.screening.cache[i][1:]) for i in ordered if i in self._pending_candidates][:8]
        screen = self.screening
        def solve():
            outcomes = []
            for ident, row, partial in batch:
                try:
                    result = screen.calculate_candidate(row)
                except (ValueError, ArithmeticError) as exc:
                    error = Result("Uavklart", str(exc))
                    result = (error, *partial[:2], error)
                outcomes.append((ident, result))
            return outcomes
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="Vernvalg"
            )
        future = self._executor.submit(solve)
        self._screening_worker = (self._catalogue_revision, future)
        self._screening_timer = self.win.after(20, self._screen_next)

    def pin(self):
        row = self.current()
        if self.screening or not row or is_dc_profile(row["data"]):
            return
        self.pinned = None if self.pinned else deepcopy(row)
        self.details()

    def plot_data(self, row):
        if self.staged_id == row["id"] and self.staged_screen:
            return self.staged_screen.installed["data"]
        if not self.screening:
            return row["data"]
        if row.get("installed"):
            return self.screening.installed_curve or row["data"]
        return self.screening.candidate(row)

    def plot(self):
        if self.pages is not None and self.pages.index("current") != 1:
            return
        row = self.current()
        if row and row["kind"] == "rcd":
            from coordination_plot import residual_plot
            from protection_picker import characteristic_data
            data = self.plot_data(row)
            if self.screening:
                data = characteristic_data(data, self.screening.context)
            records = [data]
            if self.pinned and self.pinned["kind"] == "rcd" and self.pinned["id"] != row["id"]:
                extra = self.plot_data(self.pinned)
                records.append(characteristic_data(extra, self.screening.context) if self.screening else extra)
            residual_plot(self.canvas, records)
            self.study_legend = "Jordfeilbryter · differansestrøm i mA. Se eget overstrømsvern for fasefeil."
            self.legend.configure(text=self.study_legend)
        elif row and self.screening:
            from coordination_plot import device_letter, plot
            from protection_curves import curve_evidence
            from protection_picker import characteristic_data
            from time_current import resolve_device

            screen = self.staged_screen if self.staged_id == row["id"] else self.screening
            profiles = [r for r in self.catalogue if not r.get("installed")]
            chain = screen.context.get("chain") or [self.initial]
            series, names = [], []
            for i, node in enumerate(chain):
                data = ({**row["data"], **self.plot_data(row)} if i == 0 else
                        {**node["data"], **resolve_device(node, profiles)[0]})
                terminal = screen.context["terminal_by_device"].get(node["id"], screen.context)
                evidence = characteristic_data(data, terminal)
                letter = device_letter(i)
                series.append((letter, curve_evidence(evidence, terminal.get("system")), evidence))
                names.append(f"{letter} · {row['name'] if i == 0 else node['data'].get('tag') or node['name']}")
            self.study_legend = "     ".join(names)
            self.legend.configure(text=self.study_legend)
            plot(self.canvas, series, screen.context, motor=next(iter(screen.context.get("motors", [])), None))
        elif row:
            draw_curve(
                self.canvas,
                self.plot_data(row),
                self.load,
                self.plot_data(self.pinned)
                if self.pinned and self.pinned["kind"] != "rcd" and self.pinned["id"] != row["id"]
                else None,
                context=self.context,
            )
        else:
            self.canvas.delete("all")

    def details(self):
        row = self.current()
        dc = bool((self.context or {}).get("system") == "DC" or row and is_dc_profile(row["data"]))
        if dc:
            self.pinned = None
            self.pin_button.pack_forget()
        elif not self.screening and not self.pin_button.winfo_manager():
            self.pin_button.pack(after=self.legend, anchor="w", pady=(0, 5))
        self.plot()
        self.head.configure(text=row["name"] if row else "Ingen treff")
        if self.use_button is not None:
            self.use_button.configure(
                text="Bruk justeringer" if row and self.staged_id == row["id"] else
                     "Behold montert vern" if row and row.get("installed") else "Velg vern" if self.screening else "Bruk profil",
                state="normal" if row else "disabled",
            )
        if self.study_button:
            self.study_button.configure(
                text="Strøm–tid og innstillinger…" if dc else "Sammenlign og juster…",
                state="normal" if row and row["kind"] != "rcd" else "disabled",
            )
        d = {**row["data"], **self.plot_data(row)} if row else {}
        self.pin_button.configure(
            text="Fjern sammenligningskurve"
            if self.pinned
            else "Fest kurve for sammenligning"
        )
        can_pin = not dc and not self.screening and (
            self.pinned or d.get("curve_points") or d.get("instantaneous_a") or d.get("reference_family")
            or d.get("residual_tests") or d.get("protection_model")
        )
        self.pin_button.state(["!disabled"] if can_pin else ["disabled"])
        self.legend.configure(
            text=self.study_legend if self.screening else (
                "Sammenligningsvern · " + self.pinned["name"] if self.pinned else ""
            )
        )
        text = "\n".join(
            str(d[k])
            for k in (
                "description",
                "curve_conditions",
                "equipment_ref",
                "curve_ref",
                "icn_ref",
            )
            if d.get(k)
        )
        if d.get("order_code"):
            text = f"Bestillingsnr. {d['order_code']}\n" + text
        if d.get("icn_ka"):
            text = (
                f"Icn {d['icn_ka']} kA ved {d.get('icn_voltage') or 'uavklart spenning'} · {d.get('icn_standard') or 'standard ikke angitt'}\n"
                + text
            )
        if row:
            from fault_trip_evidence import ac_operating_limit

            limit, reference = ac_operating_limit(d)
            if limit is not None:
                text += f"\nMaksimal driftsspenning · {limit:g} V AC · {reference}"
        for key, label in (
            ("device_class", "Apparattype"),
            ("thermal_setting_range_a", "Justerbar Ir (A)"),
            ("trip_class", "Utløseklasse"),
            ("magnetic_setting_a", "Magnetisk innstilling (A)"),
            ("icu_ka", "Icu (kA)"),
            ("icu_voltage", "Icu ved"),
            ("icu_standard", "Icu ifølge"),
            ("icu_ref", "Icu kilde"),
            ("residual_ma", "Jordfeilutløsning (mA)"),
            ("rcd_type", "Jordfeiltype"),
        ):
            if d.get(key) is not None:
                text += f"\n{label} · {d[key]}"
        if isinstance(d.get("icu_ratings"), list):
            for rating in d["icu_ratings"]:
                if isinstance(rating, dict) and all(k in rating for k in ("min_v","max_v","ka")):
                    text += f"\nIcu ved {rating['min_v']}–{rating['max_v']} V AC · {rating['ka']} kA"
        if self.screening and row:
            labels = (self.time_caption, "Motorstart", "Dimensjonerende strøm IB", "Overlastbeskyttelse", "Bryteevne")
            from protection_picker import PENDING_TIME

            if self.staged_id == row["id"] and self.staged_screen:
                screen = self.staged_screen
                mounted = {"id": row["id"], "installed": True}
                results = (*screen.assess_with_overload(mounted), screen.breaking(mounted))
            else:
                results = (*self.screening.assess_with_overload(row, full=False), self.screening.breaking(row))
            if results[0].label != PENDING_TIME:
                self._pending_candidates.discard(row["id"])
            for column, result in zip(("time", "motor", "drift", "overload", "breaking"), results):
                self.tree.set(row["id"], column, result.label)
            details = [
                f"{title} · {result.label}\n{result.reason}"
                for title, result in zip(labels, results)
            ]
            mode = self.detail_mode.get()
            check = self.staged_screen if self.staged_id == row["id"] and self.staged_screen else self.screening
            assessed = {"id": row["id"], "installed": True} if check is self.staged_screen else row
            fit = check.suitability(assessed, results[:4], results[4])
            self.tree.set(row["id"], "fit", fit.label)
            if mode == "Egnethet":
                text = fit.label + "\n" + fit.reason
            elif mode == "Registrert tidsgrunnlag":
                check = self.staged_screen if self.staged_id == row["id"] and self.staged_screen else self.screening
                candidate = {"id": row["id"], "installed": True} if check is self.staged_screen else row
                recorded = check.documented_time(candidate, check.candidate(candidate))
                text = "Dokumentert brytetid for registrert feiltype · " + recorded.label + "\n" + recorded.reason
            elif mode in labels:
                text = details[labels.index(mode)]
            elif mode == "Alle kriterier":
                concise = [
                    f"{name} · {result.label}\n{result.reason.splitlines()[0]}"
                    for name, result in zip(labels, results)
                ]
                text = "\n\n".join(concise)

        if self.basis_view is not None and self.pages.index("current") == 2:
            from vern_reference import display_points as test_points
            from protection_picker import characteristic_data
            self.basis_title.configure(text=row["name"] if row else "Ingen treff")
            self.test_table.delete(*self.test_table.get_children())
            self.test_items = {}
            self.basis_description = curve_basis_text(d, include_points=False) if row else ""
            if row:
                local = characteristic_data(d, self.context)
                points = test_points(local, self.context.get("system"))
                if local.get("_curve_warning"):
                    self.basis_description = local["_curve_warning"] + "\n\n" + self.basis_description
                for point in points:
                    amps = ("> " if getattr(point, "above_threshold", False) else "") + format(point.current_a, ".10g").replace(".", ",") + " A"
                    item = self.test_table.insert("", "end", values=(point.label, amps, test_time(point), point.outcome, point.condition))
                    self.test_items[item] = point
                self.test_table.configure(height=max(1, len(points)))
                if not points:
                    self.test_table.insert("", "end", values=("–", "–", "–", "Ingen prøvepunkter", ""))
            self.show_test_details()
        elif self.basis_view is None and row and row["kind"] in ("breaker", "motor_protection"):
            text = curve_basis_text(d) + "\n\n" + text

        if self.pinned:
            text += "\nGrafisk sammenligning. For selektivitetsverifikasjon kreves dokumenterte koordinasjonstabeller for apparatparet."
        self.info.set_content(text)

    def candidate_project(self, row):
        if self.staged_id == row["id"] and self.staged_project is not None:
            return self.staged_project
        from circuit_editor import CircuitDraft

        draft = CircuitDraft(self.screening.project)
        if not row.get("installed"):
            key = ("node", self.initial["id"])
            draft.change_gear_type(key, profile_variant(row))
            draft.change_data(key, apply_equipment(draft.items[key], row))
        return draft.project

    def coordinate(self):
        from protection_picker import Screening
        from time_current import edit_coordination

        row = self.current()
        if not row:
            return
        profiles = [p for p in self.catalogue if not p.get("installed")]
        selection = ("node", self.initial["id"])
        try:
            changed = edit_coordination(self.win, self.candidate_project(row), selection, profiles)
        finally:
            if self.win.winfo_exists():
                self.win.grab_set()
        if changed is not None:
            self.staged_id, self.staged_project = row["id"], changed
            device = next(n for n in changed["nodes"] if n["id"] == selection[1])
            self.staged_screen = Screening(changed, device)
            self.staged_screen.set_catalogue(profiles)
            data = device["data"]
            if data.get("dc_trip_points") and data["rating"] != row["data"].get("rating"):
                # A different dial position is a different catalogue profile.
                # Keep the staged results and main row on the same channel current.
                target = next(r for r in profiles if r["id"] == data["equipment_profile_id"])
                self.staged_id = target["id"]
                self._filtering = True
                try:
                    self.fit_filter.set("Alle")
                    if self.filters["rating"].get() != "Alle":
                        self.filters["rating"].set(facet_value(target, "rating"))
                    if not filter_profiles([target], model=self.filters["model"].get()):
                        self.filters["model"].set(data["order_code"])
                finally:
                    self._filtering = False
                self.refresh(focus=self.staged_id)
                self.tree.see(self.staged_id)
            else:
                self.details()

    def use(self):
        row = self.current()
        if row:
            if self.screening:
                self.project_result = self.candidate_project(row)
            self.result = None if row.get("installed") else deepcopy(row)
            self.win.destroy()

    def save_form(self, row):
        edited = _profile_editor(self.win, row, row["kind"] if self.kind else None)
        if edited:
            try:
                saved = self.lib.save(edited)
                self.reload_catalogue(saved["id"])
            except (ValueError, sqlite3.Error, OSError) as e:
                messagebox.showerror("Utstyrsbibliotek", str(e), parent=self.win)

    def create(self):
        data = {}
        kind = self.kind or "load"
        if self.screening:
            category = self.filters["device_class"].get()
            if category in (KINDS["rcd"], KINDS["motor_protection"]):
                kind = "rcd" if category == KINDS["rcd"] else "motor_protection"
            elif category != "Alle":
                kind = "breaker"
                data["device_class"] = category
        self.save_form({"name": "", "kind": kind, "data": data})

    def capture(self):
        d = deepcopy(self.initial.get("data", {}))
        for k in (
            "tag",
            "ex_protection_id",
            "starter_contactor_id",
            "febdok_equipment",
            "bound_device_id",
            "existing_a",
            "state",
            "inherit_settings",
            "local_only_settings",
        ):
            d.pop(k, None)
        self.save_form(
            {
                "name": d.get("model") or self.initial.get("name", ""),
                "kind": self.initial["kind"],
                "data": d,
            }
        )

    def edit(self):
        row = deepcopy(self.current())
        if row and row.get("installed"):
            return self.capture()
        if row:
            if row["id"] in {r["id"] for r in supplied_profiles(self.lib.path)}:
                row.pop("id")
                row["name"] += " · kopi"
            self.save_form(row)

    def delete(self):
        row = self.current()
        if not row or row.get("installed"):
            return
        if row["id"] in {r["id"] for r in supplied_profiles(self.lib.path)}:
            messagebox.showinfo(
                "Utstyrsbibliotek",
                "Den leverte katalogprofilen kan kopieres til en egen profil.",
                parent=self.win,
            )
            return
        if messagebox.askyesno(
            "Slett profil",
            f"Fjern {row['name']} fra det lokale biblioteket?",
            parent=self.win,
        ):
            self.lib.delete(row["id"])
            self.reload_catalogue()


def choose_equipment(master, kind=None, initial=None, load_a=None, project=None):
    try:
        dialog = EquipmentDialog(
            master, Library(), kind, initial, load_a, True, project=project
        )
    except (OSError, sqlite3.Error, ValueError) as e:
        messagebox.showerror("Utstyrsbibliotek", str(e), parent=master)
        return None
    master.wait_window(dialog.win)
    return dialog.result


def available_profiles():
    try:
        return Library().all()
    except (OSError, sqlite3.Error):
        return supplied_profiles()


def choose_protection(master, project, obj):
    """Return a private drawing with both the selected device and upstream edits."""
    previous = master.grab_current()
    try:
        dialog = EquipmentDialog(master, Library(), obj["kind"], obj, None, True, project=project)
        master.wait_window(dialog.win)
        return dialog.project_result
    except (OSError, sqlite3.Error, ValueError) as exc:
        messagebox.showerror("Vernvalg", str(exc), parent=master)
        return None
    finally:
        if previous is not None and previous.winfo_exists():
            previous.grab_set()


def manage_equipment(master):
    try:
        dialog = EquipmentDialog(master, Library(), None, None, None, False)
    except (OSError, sqlite3.Error, ValueError) as e:
        messagebox.showerror("Utstyrsbibliotek", str(e), parent=master)
        return
    master.wait_window(dialog.win)


def apply_equipment(node, profile):
    """Copy apparatus data while retaining the drawing's instance and case fields."""
    from protection_characteristics import SETTING_KEYS, setting_options, setting_ranges
    from vern_settings import PRODUCT_KEYS, retained_settings, same_product

    row = validate_profile(profile)
    if node["kind"] != row["kind"]:
        raise ValueError("Velg en profil med samme komponenttype.")
    keep = deepcopy(node["data"])
    old = keep.get("equipment_profile_fields", [])
    identity = {
        "curve_invalidated_by",
        "previous_trip_evidence",
        "manufacturer",
        "model",
        "equipment_ref",
        "rating",
        "description",
        "poles",
        "curve_ref",
        "curve_points",
        "curve_graphics",
        "curve_time_kind",
        "curve_conditions",
        "curve_setting_a",
        "curve_ir_independent",
        "instantaneous_ir_independent",
        "instantaneous_a",
        "certificate",
        "ex_type",
        "ex_marking",
        "i2_a",
        "i2_ref",
        "i2_setting_a",
        "i2_time_s",
        "previous_i2_evidence",
        "ac_breaking_ka",
        "ac_breaking_ref",
        "max_operating_ac_v",
        "max_operating_ac_ref",
        "trip_a",
        "trip_s",
        "trip_ref",
        "dc_trip_max_a",
        "dc_trip_voltage",
        "dc_connection_ref",
        "ex_te_s",
        "ex_ia_in",
        "ex_motor_ref",
    }
    instance = {
        "tag",
        "state",
        "inherit_settings",
        "local_only_settings",
        "existing_a",
        "ex_protection_id",
        "starter_contactor_id",
        "febdok_equipment",
    }
    # Catalogue declarations belong to the product. Design rules and local
    # overrides belong to the installed circuit, even in older profile snapshots.
    from standard_basis import FIELDS as standard_fields
    design_fields = {*standard_fields, "drop_limit", "drop_ref", "time_limit", "time_override", "time_reason",
                     "endpoint_time_limit", "endpoint_time_ref", "endpoint_time_override", "endpoint_time_reason"}
    declarations = {"product_standard", "icn_standard", "icu_standard"}
    keys = set(keep) | set(row["data"])
    instance.update(k for k in keys if k in design_fields or k.startswith("skip_") or k.endswith("_rule_ref")
                    or k.endswith("_standard") and k not in declarations)
    if node["kind"] in ("load", "motor", "lamp", "socket"):
        identity.update(("kw", "pf"))
    if node["kind"] in ("vfd", "ups", "inverter", "transformer"):
        identity.update(
            (
                "input_kw",
                "input_pf",
                "input_ref",
                "efficiency",
                "output_voltage",
                "output_system",
                "output_ref",
                "output_frequency",
            )
        )
    identity.update(k for k in keep if k.startswith(("bound_", "icn_", "icn1_", "icu_")))
    identity.update(
        (
            "equipment_profile_id",
            "adjustable_ir",
            "ir_a",
            "thermal_setting_range_a",
            "operating_system",
            "trip_class",
            "magnetic_setting_a",
            "device_class",
            "rcd_type",
            "residual_ma",
            "start_trace",
            "start_current_a",
            "start_duration_s",
            "start_ref",
            "start_case",
        )
    )
    identity.update(PRODUCT_KEYS)
    identity.update(("order_code", "catalogue_version", "reference_family", "pole_configuration",
                     "residual_tests", "residual_conditions", "residual_ref", "dc_trip_points", "dc_channels",
                     "dc_module_max_a", "dc_settings_a", "dc_limit_factor", "dc_switching_capacity_a",
                     "dc_voltage_range_v", "dc_nominal_v"))
    if node["kind"] in ("breaker", "motor_protection"):
        identity.update(
            (
                "trip_unit",
                "characteristic",
                "product_standard",
                "i5_a",
                "i5_ref",
                "isd_a",
                "ii_a",
                "rcd_ma",
                "frame_iu_a",
                "iu_a",
                "iu_ref",
                "ics_ka",
                "ics_ref",
                "breaking_designation",
                "source_page",
                *SETTING_KEYS,
                "protection_model",
                "rating_plug",
            )
        )
    for k in identity.union(k for k in old if isinstance(k, str)) - instance:
        keep.pop(k, None)
    values = {
        k: v
        for k, v in row["data"].items()
        if k not in instance and k not in PRODUCT_KEYS
        and not k.startswith("skip_")
        and k not in ("equipment_profile_fields", "bound_device_id", "dc_connection_ref")
    }
    if row["kind"] == "breaker" and not values.get("device_class") and profile_variant(row) in ("mcb", "rcbo"):
        values["device_class"] = device_class(row)
    # The same physical device retains its confirmed settings. A product
    # replacement starts with the new unit's own data and adjustment ranges.
    previous = node["data"]
    if same_product(previous, values):
        keep.update(retained_settings(previous, values))
        if "description" in previous and "description" not in old and "equipment_profile_fields" in previous:
            keep["description"] = previous["description"]
            values.pop("description", None)
    if (previous.get("equipment_profile_id") == row["id"]
            and previous.get("rating") == values.get("rating") and values.get("adjustable_ir")):
        from engine import number, protection_current

        candidate = protection_current({**values, "ir_a": previous.get("ir_a")})
        if candidate is not None:
            keep["ir_a"] = candidate
        active = {**values, **keep, "short_i2t": previous.get("short_i2t")}
        options = setting_options(active)
        ranges = setting_ranges(active)
        for key in (*SETTING_KEYS, "magnetic_setting_a"):
            if key == "ir_a" or key not in previous:
                continue
            raw = previous[key]
            candidate = raw if raw in ("on", "off") else number(previous, key, zero=True)
            bounds = ranges.get(key)
            in_range = bounds and isinstance(candidate, (float, int)) and bounds[0] <= candidate <= bounds[1]
            if candidate is not None and (candidate in options.get(key, ()) or in_range):
                keep[key] = candidate
    if isinstance(keep.get("febdok_equipment"), dict) and keep["febdok_equipment"].get("status") == "source":
        keep["febdok_equipment"]["status"] = "replaced"
    keep.update(values)
    if profile.get("catalogue_version"):
        keep["catalogue_version"] = profile["catalogue_version"]
    keep["equipment_profile_id"] = row["id"]
    keep["equipment_profile_fields"] = list(values)
    return keep
