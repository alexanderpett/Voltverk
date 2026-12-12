"""Project-side front panel and installation options for electronic protection.

A changed dial selects a complete, source-bound channel profile. Reset, I/O and
wiring choices document the installation, never a change to the trip timing.
The channel's electrical on/off state remains the ordinary circuit state.
"""
from copy import deepcopy
from dataclasses import dataclass
from math import isfinite

from vern_electronic import DC_CLASS


def _fmt(n):
    return f"{n:g}".replace(".", ",")


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    values: tuple
    labels: tuple
    current: object
    help: str

    @property
    def text(self):
        return self.labels[self.values.index(self.current)] if self.current in self.values else "Ikke angitt"


@dataclass(frozen=True)
class Option:
    """Physical inputs and project documentation. Never infer a commissioned value."""
    key: str
    label: str
    help: str
    choices: tuple = (("yes", "Ja"), ("no", "Nei"))

    def field(self, data):
        values = (None, *(value for value, _ in self.choices))
        labels = ("Ikke angitt", *(label for _, label in self.choices))
        return Field(self.key, self.label, values, labels, data.get(self.key), self.help)


_RST = Option("dc_remote_reset", "Fjernreset tilkoblet", "RST gjelder hele enheten. Kanaler som allerede er på påvirkes ikke.")
_SIGNAL = Option("dc_signal", "Meldekontakt i bruk", "Registrer om meldekontakten brukes i anlegget.")
_BUFFER = Option("dc_battery_buffer", "Batteribufret kilde", "Kontroller om forsyningen kan levere høy kortslutningsstrøm.")
_ADJACENT = Option("dc_side_by_side", "Tett montering", "Enheter montert side ved side uten konveksjon.")
_PREALARM = Option("dc_prewarning", "Forvarsel tilkoblet", "Felles utgang for kanaler med over 80 % belastning.")
_DUAL = Option("dc_double_feed", "Dobbel mating IN+", "80 A ved 40 °C krever to IN+ med minst 2 × 6 mm².")
_FIXED = Option("dc_fixed", "Bestilt strømvalg", "Ordresuffiks FIX låser den bestilte kanalstrømmen. Velg ønsket strøm først.",
                (("adjustable", "Justerbar"), ("fixed", "Fast · FIX")))
_CONTACT = Option("dc_contact", "Bestilt meldesignal", "NO2 melder også manuelt avslått kanal. Se ordrebekreftelsen.",
                  (("NO", "NO"), ("NO2", "NO2")))
_IOL = (
    Option("dc_startup", "Etter spenningsretur", "IO-Link 3328. Gjelder hele modulen. Fabrikkverdi er siste lagrede stilling.",
           (("last", "Siste lagrede"), ("off", "Alle av"))),
    Option("dc_channel_lock", "Lås lokal In", "IO-Link 3330. Sperrer lokal endring av kanalens merkestrøm."),
    Option("dc_storage_lock", "Lås datalagring", "IO-Link 12, bit 1. Blokkerer opplasting av parameterendringer til masteren."),
    Option("dc_parameter_lock", "Lås alle lokale In", "IO-Link 12, bit 2. Blokkerer lokal endring av alle kanalstrømmene."),
    Option("dc_interface_lock", "Lås frontknapper", "IO-Link 12, bit 3. Blokkerer alle knappefunksjonene på enheten."),
)


@dataclass(frozen=True)
class Panel:
    family: str
    factory_a: float | None = None
    options: tuple = ()


# See ABB 2CDC444002D0201 pp. 2–4, 9AKK108467A7088 rev. B pp. 5–6, 11–15,
# Phoenix MNR 9067103-04 §§5–7, MNR 9072677-03, 108147_en_00 pp. 23–25, 29.
_PANELS = {
    ("ABB", "2CDE601102R0110"): Panel("E4", 10, (_BUFFER, _RST, _SIGNAL)),
    ("ABB", "2CDE601102R0512"): Panel("A4", 12, (_BUFFER, _RST, _SIGNAL)),
    ("Phoenix Contact", "2905744"): Panel("CBM", .5, (_DUAL, _RST, _SIGNAL, _PREALARM)),
    ("Phoenix Contact", "2905743"): Panel("CBM", .5, (_RST, _SIGNAL, _PREALARM)),
    ("Phoenix Contact", "2906031"): Panel("CBMC", 4, (_SIGNAL,)),
    ("Phoenix Contact", "2906032"): Panel("CBMC", 4, (_SIGNAL,)),
    ("Phoenix Contact", "2908716"): Panel("CBMC", None, (_FIXED, _CONTACT, _SIGNAL)),
    ("Phoenix Contact", "2910411"): Panel("IOL", 4, _IOL),
    **{("ABB", "2CDE601101R" + suffix): Panel("TB", None, (_ADJACENT, _SIGNAL))
       for suffix in ("2905", "2001", "2002", "2003", "2004", "2006", "2008", "2010", "2012")},
}
_GENERIC = Panel("generic")
PRODUCT_KEYS = frozenset({"dc_channel", *(o.key for p in _PANELS.values() for o in p.options)})


def _valid(data):
    currents = data.get("dc_settings_a")
    return (data.get("device_class") == DC_CLASS and data.get("operating_system") == "DC"
            and not data.get("curve_invalidated_by")
            and type(data.get("dc_channels")) is int and 0 < data["dc_channels"] <= 128
            and isinstance(currents, list) and currents
            and all(type(i) in (int, float) and 0 < i <= 1e9 and isfinite(i) for i in currents)
            and len(set(currents)) == len(currents)
            and type(data.get("rating")) in (int, float)
            and data["rating"] in currents and data.get("curve_setting_a") == data["rating"]
            and all(isinstance(data.get(k), str) and data[k].strip()
                    for k in ("manufacturer", "model", "order_code", "curve_ref"))
            and bool(data.get("dc_trip_points")))


def _panel(data):
    return _PANELS.get((data["manufacturer"], data["order_code"]), _GENERIC)


def product_fields(data):
    """Provide current and channel choices from the selected product, even for new SKUs."""
    if not _valid(data):
        return ()
    panel = _panel(data)
    fields = []
    currents = tuple(sorted(data["dc_settings_a"]))
    if len(currents) > 1 and not (_FIXED in panel.options and data.get("dc_fixed") == "fixed"):
        fields.append(Field("rating", "Kanalstrøm In", currents, tuple(_fmt(n) + " A" for n in currents),
                            data["rating"], "Velg strømtrinn. Hele kanalprofilen og utkoblingsdataene følger med."))
    if data["dc_channels"] > 1:
        channels = tuple(range(1, data["dc_channels"] + 1))
        fields.append(Field("dc_channel", "Utgangskanal", (None, *channels),
                            ("Ikke angitt", *map(str, channels)), data.get("dc_channel"),
                            "Nummer på den fysiske utgangen. Ett vernsymbol representerer én kanal."))
    fields.extend(option.field(data) for option in panel.options)
    return tuple(fields)


def product_notes(data):
    """Show fixed behaviour and actual switch-dependent readouts, separate from calculations."""
    if not _valid(data):
        return ()
    panel = _panel(data)
    rating, channel = data["rating"], data.get("dc_channel")
    if type(channel) is not int or not 1 <= channel <= data["dc_channels"]:
        channel = None
    notes = []
    if _FIXED in panel.options and data.get("dc_fixed") == "fixed":
        notes.append(f"Fast kanalstrøm {_fmt(rating)} A · FIX.")
    if panel.family == "TB":
        notes.append("Fast merkestrøm. Innkobling typ. 0,5 s. Lokal reset.")
        if data.get("dc_side_by_side") == "yes":
            notes.append(f"Uten konveksjon maks. {_fmt(.8*rating)} A ved varig last (80 %).")
        notes.append(f"Ved 50 °C maks. {_fmt({6: 5, 8: 7, 10: 9, 12: 10.8}.get(rating, rating))} A ifølge tabell 1.")
    if panel.family in ("E4", "A4", "CBM", "CBMC", "IOL"):
        factory = f"Fabrikkvalg {_fmt(panel.factory_a)} A. " if panel.factory_a is not None else ""
        notes.append(f"{factory}Forvarsel over {_fmt(.8*rating)} A (80 %).")
    if panel.family in ("E4", "A4"):
        if channel and channel <= 4:
            notes.append(f"Kanal {channel} · innkobling typ. {100*channel} ms, "
                         f"etter reset eller underspenning typ. {(5,100,200,300)[channel-1]} ms.")
        else:
            notes.append("Velg utgangskanal for å se innkoblingsforsinkelsene.")
        if data.get("dc_remote_reset") == "yes":
            notes.append("RST · stigende flanke, minst 100 ms lav og høy.")
        if data.get("dc_battery_buffer") == "yes":
            notes.append("E4 er uegnet for batteribufret kilde." if panel.family == "E4" else
                         "Avklar batteribufret kilde med ABB.")
    if panel.family == "CBM":
        notes.append("Innkobling 100 ms per kanal. Avkjøling etter utkobling ved feil 10 s.")
        if data.get("dc_remote_reset") == "yes":
            notes.append("RST · fallende flanke, minst 50 ms høy og lav.")
        if _DUAL in panel.options:
            if data.get("dc_double_feed") == "no":
                notes.append("Én IN+ · maks. 40 A samlet. Sjekk også temperaturgrensen.")
            else:
                notes.append("Over 40 A krever dobbel IN+. 80 A ved 40 °C krever minst 2 × 6 mm².")
    if panel.family in ("CBMC", "IOL"):
        notes.append("Innkobling 100 ms per kanal. Avkjøling etter utkobling ved feil 5 s.")
        if panel.family == "IOL":
            notes.append("IO-Link · oppstart og tilgangslåser gjelder hele modulen.")
        if _CONTACT in panel.options and data.get("dc_contact") == "NO2":
            notes.append("NO2 · også manuelt avslått kanal åpner meldekontakten.")
    limit = data.get("dc_limit_factor")
    if type(limit) in (int, float) and 0 < limit <= 1e9:
        notes.append(f"Aktiv strømbegrensning typ. {_fmt(limit*rating)} A ({_fmt(limit)} × In).")
    return tuple(notes)


def same_product(before, after):
    """Never migrate manual controls across different devices sharing a nominal current."""
    return (_valid(before) and _valid(after)
            and all(before.get(k) == after.get(k) for k in
                    ("manufacturer", "order_code", "model", "dc_channels", "dc_settings_a", "poles",
                     "dc_nominal_v", "dc_voltage_range_v", "gtin")))


def retained_settings(before, after):
    if not same_product(before, after):
        return {}
    settings = {field.key: field.current for field in product_fields(before)
                if field.key in PRODUCT_KEYS and field.current is not None and field.current in field.values}
    if before["rating"] != after["rating"] and settings.get("dc_fixed") == "fixed":
        settings.pop("dc_fixed")
    return settings


def _new_rating(data, amps, profiles):
    from equipment_library import apply_equipment, supplied_profiles
    from vern_electronic import display_points
    from vern_exchange import BUNDLED_VERSION
    explicit = profiles is not None
    if not explicit:
        profiles = supplied_profiles()
    matches = [row for row in profiles if row["kind"] == "breaker"
               and row["data"].get("rating") == amps and same_product(data, row["data"])]
    version = data.get("catalogue_version")
    if version:
        matches = [r for r in matches if r.get("catalogue_version") == version]
        if not matches and version == BUNDLED_VERSION and not explicit:
            from vern_electronic import electronic_profiles
            matches = [dict(r, catalogue_version=version) for r in electronic_profiles()
                       if r["data"]["rating"] == amps and same_product(data, r["data"])]
    if len(matches) != 1 or not display_points(matches[0]["data"], "DC"):
        raise ValueError("Mangler entydig profil for dette trinnet i valgt utgave. Bruk «Velg vern…».")
    return apply_equipment({"kind": "breaker", "data": data}, matches[0])


def apply_product_setting(data, key, value, profiles=None):
    """Return an independent draft. The caller commits one undoable project edit."""
    field = next((f for f in product_fields(data) if f.key == key), None)
    if field is None or isinstance(value, bool) or value not in field.values:
        raise ValueError("Ugyldig valg for dette produktet.")
    if key == "dc_channel" and value is not None and type(value) is not int:
        raise ValueError("Velg et helt kanalnummer.")
    if value == field.current:
        return deepcopy(data)
    if key == "rating":
        return _new_rating(data, value, profiles)
    after = deepcopy(data)
    if value is None:
        after.pop(key, None)
    else:
        after[key] = value
    return after
