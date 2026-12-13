"""Selection inspector for the desktop one-line editor."""

from __future__ import annotations

import re
import tkinter as tk
from copy import deepcopy
from dataclasses import dataclass, replace
from math import isfinite
from tkinter import ttk

from localization import tr

from component_forms import (CONTEXT_CHOICES, SUGGESTIONS, inactive_fields, inherited_network,
                             refresh_inheritance, show_required, switch_state_field)
from cable_table import FIELDS as TABLE_FIELDS
from cable_table import IMPEDANCE
from equipment_types import NAMES, gear_type
from phase_loads import LINE_PAIRS
from field_guidance import guided_input, inherited_context, reference_options


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    minimum: float | None = None
    maximum: float | None = None
    positive: bool = False
    choices: tuple = ()

    def for_display(self, references=None):
        """Translate enum captions on an editor-local copy. Keep project references intact."""
        if references is not None:
            choices = tuple((key, name if key else tr(name)) for key, name in references)
        elif self.choices:
            choices = tuple((key, tr(name)) for key, name in self.choices)
        else:
            return self
        # A translation must never make two different stored values indistinguishable.
        if len({name for _, name in choices}) != len(choices):
            choices = references if references is not None else self.choices
        return replace(self, choices=choices)

    @property
    def numeric(self):
        return self.positive or self.minimum is not None or self.maximum is not None

    def read(self, raw):
        value = raw.strip()
        if not value:
            return None
        if self.choices:
            for key, display in self.choices:
                if display == value:
                    return key or None
            raise ValueError(tr("Velg en verdi i listen."))
        if not self.numeric:
            return value
        try:
            number = float(value.replace(",", "."))
        except ValueError:
            raise ValueError(tr("Skriv inn et tall.")) from None
        if not isfinite(number):
            raise ValueError(tr("Skriv inn et endelig tall."))
        if self.positive and number <= 0:
            raise ValueError(tr("Verdien må være større enn null."))
        if self.minimum is not None and number < self.minimum:
            raise ValueError(tr("Minste verdi er {limit}.", limit=f"{self.minimum:g}"))
        if self.maximum is not None and number > self.maximum:
            raise ValueError(tr("Største verdi er {limit}.", limit=f"{self.maximum:g}"))
        return number

    def display(self, value):
        if self.choices:
            return dict(self.choices).get(value or "", "")
        if value is None:
            return ""
        if isinstance(value, (float, int)):
            return str(value).replace(".", ",")
        return str(value)


class ActivePowerField(Field):
    """The project stores kW. Accept an explicit W or kW suffix on user input."""

    def read(self, raw):
        value = raw.strip()
        suffix = re.search(r"(k?w)$", value, re.IGNORECASE)
        if suffix is None:
            return super().read(value)
        magnitude = value[:suffix.start()].strip()
        if not magnitude:
            raise ValueError(tr("Oppgi effekt, for eksempel 18 W eller 0,018 kW."))
        number = super().read(magnitude)
        return number / 1000 if suffix.group(1).lower() == "w" else number


class TraceField(Field):
    def display(self, value):
        if isinstance(value, list):
            return " | ".join(
                "; ".join(str(x).replace(".", ",") for x in point)
                for point in value
                if isinstance(point, (tuple, list))
            )
        return value or ""

    def read(self, raw):
        from time_current import motor_series

        if not raw.strip():
            return None
        return [
            list(pair) for pair in motor_series({"start_trace": raw.replace("|", "\n")})
        ]


class OptionalFlag(Field):
    def display(self, value):
        key = "yes" if value in (True, "yes", "true") else "no" if value in (False, "no", "false") else ""
        return super().display(key)

    def read(self, raw):
        return {"yes": True, "no": False, None: None}[super().read(raw)]


FLAGS = (("", "Uspesifisert"), ("yes", "Ja"), ("no", "Nei"))
PHASE = Field(
    "phase",
    "Fasetilkobling",
    choices=(
        ("", "Arv fra matevei"),
        ("ABC", "L1–L2–L3 · trefase"),
        ("L1-N", "L1–N"),
        ("L2-N", "L2–N"),
        ("L3-N", "L3–N"),
        ("LN", "L–N · fase uavklart"),
        *((pair, pair.replace("-", "–")) for pair in LINE_PAIRS),
        ("LL", "L–L · fasepar uavklart"),
    ),
)
NEUTRAL = (
    OptionalFlag("neutral_same", "Nøytralleder med samme impedans som faselederen", choices=FLAGS),
    Field("neutral_area", "Tverrsnitt N (mm²)", positive=True),
    Field("neutral_rho", "Resistivitet N ved drift (Ω·mm²/m)", positive=True),
    Field("neutral_x_ohm_km", "Reaktans N (Ω/km)", minimum=0),
    Field("neutral_iz", "Korrigert strømføringsevne Iz,N (A)", positive=True),
)
MOTOR_START = (
    Field("start_current_a", "Dokumentert startstrøm (A RMS)", positive=True),
    Field("start_duration_s", "Dokumentert startvarighet (s)", positive=True),
    TraceField("start_trace", "Målt startforløp (s; A | s; A)"),
    Field("start_ref", "Kilde, startmetode og måleforhold"),
    Field("start_case", "Driftsbilde (* for alle)"),
)
TRIP_SETTING = (
    OptionalFlag("adjustable_ir", "Justerbart langtidsvern", choices=FLAGS),
    Field("ir_a", "Innstilt strøm Ir (A)", positive=True),
)
SYSTEM = Field(
    "system",
    "Strømart og faseantall",
    choices=(
        ("", "Uspesifisert"),
        ("AC1", "AC · enfase"),
        ("AC3", "AC · trefase"),
        ("DC", "DC · likestrøm"),
    ),
)
EDGE_KIND = Field(
    "kind",
    "Forbindelsestype",
    choices=(("cable", "Kabel"), ("wire", "Intern forbindelse")),
)
VOLTAGE = Field("voltage", "Nominell spenning Un (V)", positive=True)
CAPACITY = Field("capacity", "Tavlens merkestrøm (A)", positive=True)
BOARD_TEMP = Field("board_temperature_c", "Temperatur i fordelingen (°C)", minimum=-273.15)
BOARD_OPERATOR = Field("board_operator", "Betjening av fordelingen", choices=(
    ("", "Ikke angitt"), ("skilled", "Sakkyndig eller instruert person"),
    ("ordinary", "Ikke-sakkyndig person"), ("dwelling", "Bolig"),
))
BASELINE = Field("existing_a", "Eksisterende belastningsstrøm (A)", minimum=0)
LOAD = ActivePowerField("kw", "Aktiv inngangseffekt P (kW)", minimum=0)
PF = Field("pf", "Effektfaktor cos φ (AC)", positive=True, maximum=1)
SOCKET_RATING = Field("rating", "Stikkontaktens merkestrøm (A)", positive=True)
RATING = Field("rating", "Merkestrøm In (A)", positive=True)


def electronic_channel_fields(data):
    """Use the manual field only when there is no channel profile to select."""
    from vern_electronic import channel_details

    fields = () if channel_details(data) else (replace(RATING, label="Kanalstrøm In (A)"),)
    if data.get("adjustable_ir") or data.get("ir_a") is not None:
        fields += TRIP_SETTING
    return fields


def trip_inputs(data, system):
    """An empty tuple means the trip unit has its own discrete dial controls."""
    from protection_characteristics import setting_options, setting_ranges

    ranges = setting_ranges(data, system)
    if ranges:
        labels = {"ir_a": "Termisk utløser Ir", "magnetic_setting_a": "Magnetisk utløser Ii"}
        return tuple(Field(key, f"{tr(labels[key])}\n{low:g}–{high:g} A", minimum=low, maximum=high)
                     for key, (low, high) in ranges.items())
    return () if setting_options(data, system) else TRIP_SETTING


def edited_setting(data, key, value):
    """Apply a dial or complete channel variant, including linked settings."""
    from protection_characteristics import SETTING_KEYS, apply_setting, setting_options
    from vern_settings import apply_product_setting

    if key not in SETTING_KEYS:
        return apply_product_setting(data, key, value)
    if value is None:
        updated = dict(data)
        updated.pop(key, None)
        if key == "ir_a" and not setting_options(updated).get("isd_a"):
            updated.pop("isd_a", None)
    else:
        updated = apply_setting(data, key, value)
    review_input_change("breaker", data, updated, {key})
    return updated


CABLE = (
    Field("length", "Énveis kabellengde (m)", positive=True),
    Field("area", "Ledertverrsnitt (mm²)", positive=True),
    Field("iz", "Korrigert strømføringsevne Iz (A)", positive=True),
    Field("rho", "Resistivitet ved drift (Ω·mm²/m)", positive=True),
    Field("x_ohm_km", "Reaktans per leder (Ω/km)", minimum=0),
    Field("dc_rho_max", "Maks. DC-resistivitet ved feil (Ω·mm²/m)", positive=True),
)
AC_SOURCE = (
    Field(
        "ac_fault_mode",
        "Modell for trefaset kortslutning",
        choices=(("", "Uspesifisert"), ("single_source", "Én ekvivalent kilde")),
    ),
    Field("ac_fault_ref", "Kilde og driftsbilde · dokumentreferanse"),
    Field("ac_r_min", "Minste kilderesistans per fase (Ω)", minimum=0),
    Field("ac_x_min", "Minste kildereaktans per fase (Ω)", minimum=0),
    Field("ac_r_max", "Største kilderesistans per fase (Ω)", minimum=0),
    Field("ac_x_max", "Største kildereaktans per fase (Ω)", minimum=0),
    Field("ac_cmin", "Laveste spenningsfaktor cmin", positive=True),
    Field("ac_cmax", "Høyeste spenningsfaktor cmax", positive=True),
)
AC_CABLE = (
    Field("ac_r_cold", "Laveste AC-resistans per fase (Ω/km)", minimum=0),
    Field("ac_r_hot", "Høyeste AC-resistans per fase (Ω/km)", minimum=0),
    Field("ac_cable_ref", "Kabelimpedans · dokumentreferanse"),
)
AC_BREAKER = (
    Field("ac_breaking_ka", "Symmetrisk bryteevne (kA RMS)", positive=True),
    Field("ac_breaking_ref", "Vern og driftsbetingelser · referanse"),
)
DC_SOURCE = (
    Field("dc_umin", "Laveste kildespenning (V)", positive=True),
    Field("dc_rmax", "Største kilderesistans (Ω)", positive=True),
    Field("dc_ref", "Kildedata · dokumentreferanse"),
)
DC_TRIP = (
    Field("trip_a", "Garantert utløsestrøm (A)", positive=True),
    Field("trip_s", "Maks. total brytetid (s)", positive=True),
    Field("trip_ref", "DC-kurve · dokumentreferanse"),
    Field("dc_trip_max_a", "Øvre strøm for dokumentert brytetid (A)", positive=True),
    Field("dc_trip_voltage", "DC-spenning for oppgitt brytetid (V)", positive=True),
    Field("dc_connection_ref", "Dokumentasjon av polkobling, polaritet og L/R"),
)
DC_ENERGY_RANGE = (
    Field("dc_i2t_ik_max_a", "Prospektiv Ik,maks ved kabelstart (+/−, A)", positive=True),
    Field("dc_i2t_ik_ref", "DC-feilstrømsstudie · kilde til maksimalverdi"),
)
DC_RETURN = Field("dc_return_path", "Utførelse av returleder", choices=(
    ("", "Ikke bekreftet"), ("equal", "Lik lengde, materiale og tverrsnitt som turleder"),
    ("other", "Annen returvei"),
))
TIME = (
    Field("time", "Dokumentert total brytetid (s)", positive=True),
    Field("time_ref", "Brytetid · dokumentreferanse"),
    Field("time_limit", "Største tillatte utkoblingstid (s)", positive=True),
    Field("time_rule_ref", "Kravgrunnlag · utgave og punkt"),
    Field("time_override", "Overstyrt tidsgrense (s)", positive=True),
    Field("time_reason", "Begrunnelse for overstyring"),
    Field(
        "time_fault_kind",
        "Brytetidens feilgrunnlag",
        choices=(
            ("", "Uspesifisert"),
            ("external", "Ekstern feilberegning"),
            ("DC", "DC"),
            ("3P", "Trefase"),
            ("LL", "L–L"),
            ("LN", "L–N"),
            ("LPE", "L–PE"),
        ),
    ),
    Field("time_fault_a", "Verifisert feilstrømpunkt (A)", positive=True),
    Field("time_device_id", "ID for vernet i tidsgrunnlaget"),
    Field("time_case", "Dokumentert driftsbilde"),
)
TIME = (
    *TIME,
    Field(
        "time_method",
        "Tidsmetode",
        choices=(
            ("", "Standard (dokumentert tid)"),
            ("external", "Ekstern brytetid"),
            ("certified_range", "Garantert tid over feilstrømområde"),
        ),
    ),
    Field("time_source_ref", "Vedvarende feilstrøm i driftsbildet · referanse"),
)
ENDPOINT_TIME = (
    Field("endpoint_time_limit", "Tillatt brytetid ved kortslutning (s)", positive=True),
    Field("endpoint_time_ref", "Kravgrunnlag · dokument, utgave og punkt"),
    Field("endpoint_time_override", "Prosjektets avvikende tidsgrense (s)", positive=True),
    Field("endpoint_time_reason", "Begrunnelse for avvikende grense"),
)
PHASE_WITHSTAND = (
    Field("adiabatic_k", "Faselederens materialfaktor k (A√s/mm²)", positive=True),
    Field("let_through_i2t", "Største gjennomslupne I²t (A²s)", positive=True),
    Field("adiabatic_ref", "Materiale og temperaturgrenser · kilde"),
    Field("let_through_i2t_ref", "Øvre gjennomsluppet I²t · kilde"),
)
BOUND = (
    Field("bound_device_id", "ID for installert vern"),
    Field(
        "bound_fault_kind",
        "Feiltype",
        choices=(
            ("", "Uspesifisert"),
            ("3P", "Trefase"),
            ("LL", "L–L"),
            ("LN", "L–N"),
            ("LPE", "L–PE"),
        ),
    ),
    Field(
        "bound_system",
        "Strømart og faseantall",
        choices=(("", "Uspesifisert"), ("AC1", "AC · enfase"), ("AC3", "AC · trefase")),
    ),
    Field("bound_voltage", "Nominell spenning Un (V)", positive=True),
    Field("bound_hz", "Frekvens (Hz)", positive=True),
    Field("bound_setting_a", "Verninnstilling (A)", positive=True),
    Field(
        "bound_i_min", "Minste feilstrøm i dokumentert område (A RMS)", positive=True
    ),
    Field(
        "bound_i_max", "Største feilstrøm i dokumentert område (A RMS)", positive=True
    ),
    Field("bound_t_s", "Garantert største totale brytetid (s)", positive=True),
    Field("bound_ref", "Modell, dokument, utgave og side"),
    Field("bound_conditions", "Omfang, poler, temperatur og innstilling"),
)
DROP = (
    Field("drop_limit", "Maks. spenningsfall (%)", minimum=0),
    Field("drop_ref", "Kravgrunnlag · utgave og punkt"),
    Field("drop_override", "Overstyrt grense (%)", minimum=0),
    Field("drop_reason", "Begrunnelse for overstyring"),
)
TYPES = {**NAMES, "edge": "Forbindelse"}
META = tuple(
    Field(k, label)
    for k, label in (
        ("description", "Beskrivelse"),
        ("manufacturer", "Fabrikat"),
        ("model", "Modell"),
        ("certificate", "Sertifikatnummer"),
        ("ex_type", "Eksplosjonsvern / Ex-type"),
        ("ex_marking", "Full Ex-merking"),
        ("equipment_ref", "Datablad / kildereferanse"),
    )
)
MOTOR = (
    Field("ex_te_s", "Motorens tE-tid (s)", positive=True),
    Field("ex_ia_in", "Startstrømforhold IA/In", positive=True),
    Field("ex_motor_ref", "Motorskilt / sertifikatreferanse"),
    Field("ex_protection_id", "ID for motorens vern"),
    Field("ex_trip_s", "Største totale brytetid (s)", positive=True),
    Field("ex_trip_ia_in", "IA/In brukt ved brytetidskontroll", positive=True),
    Field("ex_trip_ref", "Verninnstilling og kurvereferanse"),
)
EARTH = (
    Field("earth_roles", "Jordingsfunksjoner (PE, IS, IE, FE)"),
    *(
        Field("earth_" + role.lower() + "_ref", role + " · vurderingsreferanse")
        for role in ("PE", "IS", "IE", "FE")
    ),
)
EXTENSION = (
    Field(
        "ext_criteria",
        "Dimensjonerende kriterier",
        choices=(
            ("", "Standard · spenningsfall"),
            ("drop", "Spenningsfall"),
            ("fault", "Minste feilstrøm"),
            ("both", "Spenningsfall og minste feilstrøm"),
        ),
    ),
    Field("ext_area", "Tverrsnitt (mm²)", positive=True),
    Field("ext_cores", "Antall ledere (valgfritt)", minimum=1),
    Field("ext_rho", "Resistivitet (Ω·mm²/m)", positive=True),
    Field("ext_x_ohm_km", "Reaktans per leder (Ω/km)", minimum=0),
    Field("ext_current", "Dimensjonerende strøm IB (A)", positive=True),
    Field("ext_pf", "Effektfaktor", positive=True, maximum=1),
    Field("ext_drop_limit", "Tillatt samlet spenningsfall (%)", minimum=0),
    Field("ext_length", "Ønsket skjøteledningslengde (m)", minimum=0),
    Field("ext_ref", "Dimensjoneringsgrunnlag"),
)
EXTENSION_FAULT = (
    Field(
        "ext_fault_kind",
        "Feiltype",
        choices=(
            ("", "Uspesifisert"),
            ("LL", "L–L"),
            ("LN", "L–N"),
            ("LPE", "L–PE"),
            ("DC", "DC · topolet"),
        ),
    ),
    Field("ext_fault_r_km", "Største varme sløyferesistans (Ω/km)", positive=True),
    Field("ext_fault_x_km", "Største sløyfereaktans (Ω/km)", minimum=0),
    Field("ext_fault_trip_a", "Garantert strømterskel (A)", positive=True),
    Field("ext_fault_trip_s", "Øvre total brytetid (s)", positive=True),
    Field("ext_fault_protection_id", "ID for vernet i aktiv matevei"),
    Field("ext_fault_trip_ref", "Dokumentert verninnstilling og utgave"),
    Field("ext_fault_time_limit", "Største tillatte utkoblingstid (s)", positive=True),
    Field("ext_fault_rule_ref", "Kravgrunnlag · utgave og punkt"),
)
CONVERTER = (
    Field("input_kw", "Dokumentert total inngangseffekt (kW)", minimum=0),
    Field("input_pf", "Effektfaktor på inngang", positive=True, maximum=1),
    Field("efficiency", "Virkningsgrad η (0–1)", positive=True, maximum=1),
    Field("input_ref", "Inngangsdata · referanse"),
    Field("output_system", "System på utgang", choices=SYSTEM.choices),
    Field("output_voltage", "Utgangsspenning (V)", positive=True),
    Field("output_frequency", "Utgangsfrekvens (Hz)", positive=True),
    Field("output_ref", "Utgangsmodell · referanse"),
)
FEEDTHROUGH = (
    Field("feedthrough_kw", "Eget effektforbruk (kW)", minimum=0),
    Field("feedthrough_pf", "Effektfaktor for eget forbruk", positive=True, maximum=1),
)
LOOP = (
    Field(
        "loop_kind",
        "Feiltype",
        choices=(("", "Uspesifisert"), ("LL", "L–L"), ("LN", "L–N"), ("LPE", "L–PE")),
    ),
    Field("loop_r_cold", "Kald sløyferesistans (Ω/km)", minimum=0),
    Field("loop_r_hot", "Varm sløyferesistans (Ω/km)", minimum=0),
    Field("loop_x", "Reaktans for hel sløyfe (Ω/km)", minimum=0),
    Field("loop_ref", "Sløyfeimpedans · referanse"),
)
PE = (
    Field("pe_area", "PE-lederens tverrsnitt (mm²)", positive=True),
    Field("pe_k", "PE-materialfaktor k", positive=True),
    Field("pe_i2t", "Gjennomsluppet I²t (A²s)", positive=True),
    Field("pe_thermal_ref", "PE-materiale og temperaturgrenser · kilde"),
    Field("pe_i2t_ref", "Øvre gjennomsluppet I²t ved jordfeil · kilde"),
)
PROTECTION = (
    Field("i2_a", "Vernets konvensjonelle utløsestrøm I₂ (A)", positive=True),
    Field("i2_ref", "I₂ · dokumentreferanse"),
    Field("i2_setting_a", "Ir for dokumentert I₂ (A)", positive=True),
    Field("i2_time_s", "Dokumentert konvensjonell prøvetid (s)", positive=True),
)


def affected_trip_fields(settings):
    """Time bounds follow every trip dial. Only thermal adjustments invalidate I₂."""
    fields = (*BOUND, *DC_TRIP)
    if {"rating", "adjustable_ir", "ir_a", "tr_s"} & settings:
        fields += PROTECTION
    return {field.key for field in fields}


I2_RULES = (
    Field("i2_factor", "Grensefaktor for I₂/Iz", positive=True),
    Field("i2_rule_ref", "I₂-krav · utgave og punkt"),
)
BASIS = (
    SYSTEM,
    VOLTAGE,
    Field("frequency", "Frekvens (Hz)", positive=True),
    Field("earthing", "Fordelingssystem"),
    Field("ambient_temp", "Omgivelsestemperatur (°C)"),
    Field("installation", "Forlegningsmåte"),
    *I2_RULES,
    *DROP[:2],
    TIME[2],
    TIME[3],
    *ENDPOINT_TIME,
)
RCD_DATA = (
    Field("residual_ma", "Merkeutløsestrøm IΔn (mA)", positive=True),
    Field("rcd_type", "Jordfeilvernets type"),
)
SWITCHED = {"source", "rcd", "breaker", "motor_protection", "bus_tie", "switch", "contactor"}
CONVERTS = {"ups", "transformer", "vfd", "inverter"}
STATE = Field(
    "state",
    "Normalstilling",
    choices=(("", "Standard"), ("closed", "Lukket"), ("open", "Åpen"), ("unknown", "Uavklart")),
)
CRITERIA = {
    "capacity": "Tavlekapasitet",
    "rating": "Vernets merkestrøm",
    "protection_system": "Strømart for vernet",
    "load": "Dimensjonerende strøm IB",
    "ampacity": "Kabelens strømføringsevne",
    "protection": "Koordinering av leder og vern",
    "drop": "Spenningsfall",
    "time": "Utkoblingstid",
    "endpoint_protection": "Kortslutning ved kursenden",
    "fault": "DC-feilstrøm",
    "ac_fault": "Trefaset kortslutning",
}
OBJECT_CHECKS = {
    "board": ("capacity",),
    "breaker": ("rating", "protection_system", "ac_fault"),
    "load": ("load",),
    "edge": ("ampacity", "protection", "drop", "time", "fault", "ac_fault"),
}
CRITERIA.update(
    i2="Konvensjonell utløsestrøm I₂",
    adiabatic="Adiabatisk holdfasthet",
    loop_fault="Feilsløyfe",
    ex_te="Motorens tE-tid",
    extension="Skjøteledningslengde",
    pe_adiabatic="PE-lederens termiske holdfasthet",
)
CRITERIA.update(
    {
        f"earth_{role.lower()}": role + "-dokumentasjon"
        for role in ("PE", "IS", "IE", "FE")
    }
)
OBJECT_CHECKS.update(
    motor_protection=OBJECT_CHECKS["breaker"],
    motor=("load", "ex_te"),
    socket=("load", "extension"),
    lamp=("load",),
    edge=(*OBJECT_CHECKS["edge"], "endpoint_protection", "i2", "adiabatic", "loop_fault", "pe_adiabatic"),
)
STATUS = {
    "calculated": ("Beregnet", "#245775"),
    "pass": ("Innenfor", "#216842"),
    "fail": ("Overskredet", "#a13224"),
    "pending": ("Uavklart", "#855e15"),
    "skipped": ("Utelatt", "#5b6874"),
}


def review_input_change(kind, before, values, edited):
    """Remove superseded catalogue/curve evidence from a manual object edit."""
    changed = {key for key in edited if before.get(key) != values.get(key)}
    if not changed:
        return ""
    notice = ""
    if kind == "edge":
        profile = before.get("cable_basis")
        changed_profile = isinstance(profile, dict) and bool(
            changed.intersection({"area", "iz", "kind"})
            or changed.intersection(IMPEDANCE).intersection(profile)
        )
        cleared = []

        def clear(key):
            if key in values and key not in edited:
                values.pop(key)
                cleared.append(key)

        if not profile:
            from cable_table import E_LAYOUT
            route_change = bool(changed & {"installation", "cable_grouping", "cable_factor"})
            # The editor also exposes E fields when the method is inherited from the feeder.
            if (values.get("installation") in (None, "", "E")
                    and changed.intersection((*E_LAYOUT, "cable_e_clearance"))):
                route_change = True
            if "cable_extra_factor" in changed and (before.get("cable_extra_factor") or 1) != (values.get("cable_extra_factor") or 1):
                route_change = True
            if route_change:
                clear("iz")
                clear("neutral_iz")

        if "ambient_temp" in changed:
            from cable_catalog import ambient_value

            try:
                same_temperature = ambient_value(before.get("ambient_temp")) == ambient_value(values.get("ambient_temp"))
            except ValueError:
                same_temperature = False
            if same_temperature:
                changed.remove("ambient_temp")
            elif not profile:
                clear("iz")
                clear("neutral_iz")

        if changed.intersection({"area", "kind", "ambient_temp", "cable_material", "material", "conductor_temperature"}):
            clear("mesh_op_r_km")
        if "area" in changed:
            clear("iz")
            for key in ("ac_r_cold", "ac_r_hot", "ac_cable_ref"):
                clear(key)
        fault_inputs = {
            "area",
            "length",
            "x_ohm_km",
            "dc_rho_max",
            "ac_r_cold",
            "ac_r_hot",
            "kind",
        }
        if any(before.get(k) is not None for k in changed & fault_inputs):
            clear("time")
            clear("time_ref")
        if changed & {"neutral_same", "neutral_area", "neutral_rho", "neutral_x_ohm_km"}:
            values.pop("neutral_auto", None)
            values["neutral_overridden"] = True
        if changed_profile:
            values.pop("cable_product", None)
            values.pop("cable_context", None)
            if before.get("neutral_auto"):
                for key in ("neutral_same", "neutral_area", "neutral_rho", "neutral_x_ohm_km", "neutral_auto"):
                    if key not in edited:
                        values.pop(key, None)
            values.pop("cable_basis", None)
            clear("iz")
            for key in IMPEDANCE:
                if key in profile and before.get(key) == profile[key]:
                    clear(key)

        labels = {
            "iz": "Iz",
            "neutral_iz": "Iz,N",
            "mesh_op_r_km": "stasjonær kabelmotstand",
            "rho": "resistivitet",
            "dc_rho_max": "varm DC-resistivitet",
            "x_ohm_km": "reaktans",
            "ac_r_cold": "kald AC-resistans",
            "ac_r_hot": "varm AC-resistans",
            "ac_cable_ref": "impedansreferanse",
            "time": "dokumentert brytetid",
            "time_ref": "brytetidens kilde",
        }
        notice = "Koblingen til kabeltabellen er fjernet. " if changed_profile else ""
        if cleared:
            notice += (
                "Bekreft nye verdier for " + ", ".join(labels[k] for k in cleared) + "."
            )
        return notice.strip()

    if kind in ("breaker", "motor_protection", "rcd"):
        from protection_characteristics import SETTING_KEYS

        product_fields = values.get("equipment_profile_fields", ())
        if "description" in changed and "description" in product_fields:
            values["equipment_profile_fields"] = [k for k in product_fields if k != "description"]
        settings = changed & {*SETTING_KEYS, "magnetic_setting_a", "adjustable_ir"}
        if settings:
            # The archived plot keeps its documented absolute amperes and
            # setting. The graph checks applicability at the new Ir.
            for k in affected_trip_fields(settings):
                if k not in edited:
                    values.pop(k, None)
            notice = "Innstillingen er endret. Bekreft tilhørende utløserdata."
        if any(
            k in edited and values.get(k) != before.get(k)
            for k in ("manufacturer", "model", "rating", "order_code")
        ):
            from vern_settings import PRODUCT_KEYS
            cleared = []
            for k in (
                *(field.key for field in BOUND),
                *PRODUCT_KEYS,
                "order_code",
                "gtin", "etim_class", "etim_release",
                "dc_trip_max_a", "dc_trip_voltage", "dc_connection_ref",
                *(("description",) if "description" in product_fields else ()),
                "catalogue_version", "reference_family", "pole_configuration",
                "residual_tests", "residual_conditions", "residual_ref",
                "dc_trip_points", "dc_voltage_range_v", "dc_nominal_v", "dc_channels",
                "dc_module_max_a", "dc_settings_a", "dc_limit_factor", "dc_switching_capacity_a",
                "equipment_profile_id",
                *SETTING_KEYS,
                "adjustable_ir",
                "thermal_setting_range_a",
                "magnetic_setting_range_a",
                "trip_class",
                "magnetic_setting_a",
                "rcd_type",
                "residual_ma",
                "rcd_ma",
                "operating_system",
                *(key for key in values if key.startswith("icu_")),
                "icn_ka",
                "icn_voltage",
                "icn_ref",
                "icn_standard",
                "curve_points",
                "curve_setting_a",
                "curve_ir_independent",
                "instantaneous_ir_independent",
                "instantaneous_a",
                "curve_ref",
                "curve_conditions",
                "equipment_ref",
                "i2_a",
                "i2_ref",
                "i2_setting_a",
                "i2_time_s",
                "trip_a",
                "trip_s",
                "trip_ref",
                "ac_breaking_ka",
                "ac_breaking_ref",
            ):
                if k in values and k not in edited:
                    values.pop(k)
                    cleared.append(k)
            if cleared:
                notice = "Vernidentiteten er endret. Kontroller produktdata og kurve for det nye vernet."
    return notice


class Inspector(ttk.Frame):
    """Editable dock. A field stays empty until the designer assigns a value."""

    def __init__(self, master, on_apply, on_message):
        super().__init__(master, width=290)
        self.on_apply, self.on_message = on_apply, on_message
        self.selection = self.obj = None
        self._dirty = self._building = False
        self._board_readouts = ()
        self._fields = {}
        self._skips = {}
        self._edited = set()
        self.on_coordination = self.on_cable_table = self.on_equipment = self.on_upstream = None
        self.on_circuit_editor = None
        self.on_norm_basis = None
        self._tooltips_enabled = True
        self._tip = self._tip_after = None
        self._groups_by_field = {}
        self._field_rows = {}
        self._context_groups = {}
        self._criteria_rows = {}
        self._inactive = set()
        self._inherit = self._local_keys = self._local_list = None
        self._drop_scope = None
        self._expanded = {}
        self._error = tk.StringVar(self)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        # Standard Tk named fonts respect the platform DPI setting.
        style = ttk.Style(self)
        bg = style.lookup("TFrame", "background") or "#f4f5f6"
        style.configure(
            "VoltInspectorHeading.TLabel", font=("TkDefaultFont", 13, "bold")
        )
        style.configure(
            "VoltInspectorGroup.TButton",
            anchor="w",
            background="#edf2f4",
            relief="flat",
            borderwidth=0,
            padding=(7, 5),
        )
        self.title = ttk.Label(
            self, text=tr("Egenskaper"), style="VoltInspectorHeading.TLabel"
        )
        self.title.grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(9, 5)
        )
        self.caption = ttk.Label(self, foreground="#566a76", wraplength=248)
        self.caption.grid(
            row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6)
        )
        self.view = tk.Canvas(self, width=260, height=120, highlightthickness=0, bg=bg)
        self.view.grid(row=2, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self, command=self.view.yview)
        scroll.grid(row=2, column=1, sticky="ns")
        self.view.configure(yscrollcommand=scroll.set, yscrollincrement=12)
        self.body = ttk.Frame(self.view, padding=(10, 1, 7, 8))
        self.window = self.view.create_window(0, 0, anchor="nw", window=self.body)
        self.body.bind("<Configure>", self._geometry)
        self.view.bind("<Configure>", self._viewport)
        footer = ttk.Frame(self, padding=(10, 6))
        footer.grid(row=3, column=0, columnspan=2, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(
            footer, textvariable=self._error, foreground="#a13224", wraplength=245
        ).grid(column=0, row=0, columnspan=2, sticky="ew")
        self.revert_button = ttk.Button(
            footer, text=tr("Tilbakestill felt"), command=self.revert
        )
        self.revert_button.grid(row=1, column=0, sticky="w")
        self.apply_button = ttk.Button(footer, text=tr("Bruk"), command=self.flush)
        self.apply_button.grid(row=1, column=1, sticky="e")
        self.show({}, None, [])

    def _geometry(self, event=None):
        region = self.view.bbox("all")
        if region:
            self.view.configure(
                scrollregion=(0, 0, region[2], max(region[3], self.view.winfo_height()))
            )

    def _viewport(self, event):
        self.view.itemconfigure(self.window, width=event.width)
        self._geometry()

    def _wheel(self, event):
        if getattr(event, "num", 0) == 4:
            steps = -3
        elif getattr(event, "num", 0) == 5:
            steps = 3
        elif event.delta:
            steps = -(1 if event.delta > 0 else -1) * max(
                1, round(abs(event.delta) / 120) * 3
            )
        else:
            return
        self.view.yview_scroll(steps, "units")
        return "break"

    def _bind_wheel(self, parent):
        for item in (parent, *parent.winfo_children()):
            if item is not parent and item.winfo_children():
                self._bind_wheel(item)
            for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                item.bind(event, self._wheel)

    def _mark(self, *_):
        if not self._building:
            if not self._dirty:
                for group in self._board_readouts:
                    for child in group.winfo_children():
                        child.destroy()
                    ttk.Label(group, text=tr("Bruk endringene for å oppdatere resultatene."), wraplength=220).pack(anchor="w")
            self._dirty = True
            self._error.set("")
            self.revert_button.state(["!disabled"])
            self.apply_button.state(["!disabled"])

    def _group(self, label, default=False):
        kind = "edge" if self.selection[0] == "edge" else self.obj["kind"]
        key = (kind, label)
        opened = self._expanded.get(key, default)
        outer = ttk.Frame(self.body)
        outer.pack(fill="x", pady=(5, 1))
        body = ttk.Frame(outer, padding=(3, 3, 3, 3))

        def show_group():
            nonlocal opened
            opened = not opened
            self._expanded[key] = opened
            update()

        button = ttk.Button(
            outer, style="VoltInspectorGroup.TButton", command=show_group
        )
        button.pack(fill="x")

        def update():
            button.configure(text=("−  " if opened else "+  ") + tr(label))
            if opened:
                body.pack(fill="x")
            else:
                body.pack_forget()

        update()
        body.heading = button
        body.reveal = lambda: show_group() if not opened else None
        return body

    def _reference_field(self, field, current):
        field = switch_state_field(field, self.obj.get("kind"), self.obj.get("data"))
        options = reference_options(field.key, self._last_project, self.obj, current)
        return field.for_display(options)

    def _field(self, parent, field, value):
        field = self._reference_field(field, value)
        row = ttk.Frame(parent)
        row.pack(fill="x")
        self._field_rows[field.key] = row
        ttk.Label(row, text=tr(field.label), wraplength=225).pack(anchor="w", pady=(4, 1))
        display = field.display(value)
        options = [title for _, title in field.choices] if field.choices else None
        if options is not None and value not in (None, "") and not display:
            display = str(value)
            options.insert(0, display)
        variable = tk.StringVar(self, value=display)
        entry = guided_input(
            row, variable, field.key, label=tr(field.label), choices=options, numeric=field.numeric,
            suggestions=SUGGESTIONS.get(field.key, ()),
            effective=self._input_context, data=self.obj["data"], kind=self.obj.get("kind", "edge"),
            hover_enabled=lambda: self._tooltips_enabled, width=14,
        )
        entry.pack(fill="x", pady=(0, 3))
        variable.trace_add("write", lambda *_: self._field_edited(field.key))
        entry.bind("<Return>", lambda _: (self.flush(), "break")[1])
        self._fields[field.key] = field, variable, entry
        self._groups_by_field[field.key] = parent

    @staticmethod
    def _show_row(widget, visible, **options):
        if visible == bool(widget.winfo_manager()):
            return
        if not visible:
            widget.pack_forget()
            return
        children = widget.master.winfo_children()
        following = next((c for c in children[children.index(widget) + 1:] if c.winfo_manager() == "pack"), None)
        widget.pack(before=following, **options)

    def _refresh_context(self, *_):
        if self._inherit is not None and self._inherit.get() != self._inherit_enabled:
            self._inherit_enabled = self._inherit.get()
            self._inherited_network = inherited_network(self._last_project, self.selection, self.obj, self._effective,
                                                       inherit=self._inherit_enabled)
        kind = self.obj.get("kind", "edge")
        fields = {key: row[0] for key, row in self._fields.items()}
        inactive = inactive_fields(fields, lambda k: self._fields[k][1].get(), kind,
                                   self._inherited_network, self.obj["data"])
        for key in self._inactive ^ inactive:
            if key in self._field_rows:
                self._show_row(self._field_rows[key], key not in inactive, fill="x")
        self._inactive = inactive
        refresh_inheritance(self._last_project, self.obj, self._fields, self._inherited_network, self._input_context)
        show_required(self._fields, kind, self.obj["data"], self._input_context, inactive)
        for frame, keys in self._context_groups.items():
            self._show_row(frame.master, not keys <= inactive, fill="x", pady=(5, 1))
        for key, widget in self._criteria_rows.items():
            self._show_row(widget, key + "_standard" not in inactive, anchor="w")

    def _field_edited(self, key):
        if not self._building:
            self._edited.add(key)
            if key in CONTEXT_CHOICES:
                self._refresh_context()
            else:
                show_required(self._fields, self.obj.get("kind", "edge"), self.obj["data"],
                              self._input_context, self._inactive)
            self._mark()

    def set_tooltips(self, enabled):
        self._tooltips_enabled = bool(enabled)
        if not enabled:
            self._hide_tip()

    def _hide_tip(self, *_):
        if self._tip_after:
            self.after_cancel(self._tip_after)
            self._tip_after = None
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def _hover(self, widget, hint):
        def enter(event):
            self._hide_tip()
            if not self._tooltips_enabled:
                return
            pos = (event.x_root + 10, event.y_root + 18)

            def pop():
                self._tip_after = None
                if not widget.winfo_exists():
                    return
                self._tip = tk.Toplevel(self)
                self._tip.wm_overrideredirect(True)
                self._tip.wm_geometry(f"+{pos[0]}+{pos[1]}")
                ttk.Label(
                    self._tip,
                    text=tr(hint),
                    padding=7,
                    wraplength=285,
                    relief="solid",
                    borderwidth=1,
                ).pack()

            self._tip_after = self.after(650, pop)

        widget.bind("<Enter>", enter, add="+")
        widget.bind("<Leave>", self._hide_tip, add="+")
        widget.bind("<Button-1>", self._hide_tip, add="+")

    def focus_field(self, key):
        if key not in self._fields or key in self._inactive:
            return False
        frame = self._groups_by_field[key]
        if hasattr(frame, "reveal"):
            frame.reveal()
        self.update_idletasks()
        self._geometry()
        entry = self._fields[key][2]
        dy = entry.winfo_rooty() - self.body.winfo_rooty()
        self.view.yview_moveto(max(0, dy - 30) / max(1, self.body.winfo_height()))
        entry.focus_set()
        return True

    def _action(self, parent, label, callback):
        if callable(callback):
            ttk.Button(
                parent, text=tr(label), command=lambda: callback() if self.flush() else None
            ).pack(fill="x", pady=2)

    def _upstream(self):
        if self.on_upstream:
            self.on_upstream()
            return
        from upstream import edit_source

        updated = edit_source(self, self.obj)
        if updated is not None:
            self.on_apply(self.selection, self.obj.get("name", ""), updated)

    def _data_group(self, title, fields, opened=False, hint=None):
        frame = self._group(title, opened)
        self._context_groups[frame] = {f.key for f in fields}
        if hint:
            self._hover(frame.heading, hint)
        for field in fields:
            value = self.obj.get("data", {}).get(field.key)
            if field.key == "kind" and value is None:
                value = "cable"
            self._field(frame, field, value)
        return frame

    def show(self, project, selection, checks):
        """Call flush before replacing the model, changing selection or changing project."""
        same = selection is not None and selection == self.selection
        if same and self._dirty:
            return
        position = self.view.yview()[0] if same else 0.0
        self._last_project = project
        self._last_checks = checks
        self.product_settings = self._product_draft = None
        self._board_readouts = ()
        self._building = True
        self._dirty = False
        self._fields.clear()
        self._skips.clear()
        self._groups_by_field.clear()
        self._field_rows.clear()
        self._context_groups.clear()
        self._criteria_rows.clear()
        self._inactive.clear()
        self._hide_tip()
        self._inherit = self._local_keys = self._local_list = None
        self._drop_scope = None
        self._edited.clear()
        for child in self.body.winfo_children():
            child.destroy()
        self.selection = selection
        self._cable_project = project
        self.obj = None
        self._error.set("")
        self.apply_button.state(["disabled"])
        self.revert_button.state(["disabled"])
        if selection:
            scope, ident = selection
            self.obj = next(
                (
                    o
                    for o in project.get(
                        {"node": "nodes", "edge": "edges"}.get(scope, ""), []
                    )
                    if o["id"] == ident
                ),
                None,
            )
        if self.obj is None:
            self.selection = None
            self.caption.configure(text=tr("Ingen markering"))
            ttk.Label(
                self.body,
                text=tr("Velg et symbol eller en forbindelse på tegningen."),
                wraplength=225,
                foreground="#536674",
            ).pack(anchor="w", pady=10)
        else:
            self._populate(project, checks or [])
            self._refresh_context()
        self._building = False
        self._bind_wheel(self.body)
        self.view.bind("<MouseWheel>", self._wheel)
        self.update_idletasks()
        self._geometry()
        self.view.yview_moveto(position)

    def _populate(self, project, checks):
        scope, ident = self.selection
        obj = self.obj
        kind = obj["kind"] if scope == "node" else "edge"
        from engineering import resolve_settings

        self._effective = resolve_settings(project, scope, ident)
        self._input_context = inherited_context(self._effective, project, ident)
        self._inherit_enabled = obj["data"].get("inherit_settings", True)
        self._inherited_network = inherited_network(project, self.selection, obj, self._effective)
        self.caption.configure(text=f"{tr(TYPES.get(kind, kind))}  ·  {ident}")
        selected = [
            r for r in checks if r.get("scope") == scope and r.get("id") == ident
        ]
        data = obj.get("data", {})
        if scope == "node":
            self._action(
                self.body,
                "Velg vern…"
                if kind in ("breaker", "motor_protection", "rcd")
                else "Velg utstyr…",
                self.on_equipment,
            )
        if kind in (
            "breaker",
            "motor_protection",
            "motor",
            "load",
            "lamp",
            "socket",
            "edge",
        ):
            self._action(self.body, "Strøm–tid-diagram for kursen…", self.curve)
        base = self._group("Identitet", True)
        self._field(base, Field("_name", "Navn i tegningen" if kind == "board" else "Navn"), obj.get("name"))
        self._field(base, Field("tag", "Identifikasjon" if kind == "board" else "Tag"), data.get("tag"))
        if kind == "edge":
            names = {n["id"]: n.get("name") or n["id"] for n in project["nodes"]}
            ttk.Label(
                base,
                text=f"{names[obj['source']]} → {names[obj['target']]}",
                wraplength=225,
            ).pack(anchor="w")
            self._field(base, EDGE_KIND, data.get("kind", "cable"))
        if kind == "board":
            self._data_group(
                "Data for fordelingen", (META[0], CAPACITY, BOARD_TEMP, BOARD_OPERATOR, BASELINE), True,
                "Oppgi 0 A for eksisterende last når alle lastene er tegnet.",
            )
            from board_overview import board_summary, board_supply
            area = self._group("Belastning i valgt driftsbilde", True)
            for label, value in board_summary(selected, self._effective):
                ttk.Label(area, text=f"{label} · {value}", wraplength=220).pack(anchor="w")
            feed = self._group("Innmating og feilstrøm")
            self._board_readouts = (area, feed)
            for label, value in board_supply(project, ident, checks):
                ttk.Label(feed, text=f"{label} · {value}", wraplength=220).pack(anchor="w")
        if kind in SWITCHED:
            self._data_group(
                "Koblingsstilling",
                (STATE,),
                hint="Normalstilling brukes når driftsbildet mangler egen stilling.",
            )
        if kind in ("switch", "contactor", "bus_tie", "junction_box", "junction"):
            self._data_group("Apparatdata", (RATING, *FEEDTHROUGH), kind != "junction")
        if kind in ("board", "source"):
            self._data_group("Forsyningsdata", (SYSTEM, VOLTAGE), True)
            if kind == "source" or not any(
                e["target"] == ident for e in project["edges"]
            ):
                if self.on_upstream:
                    self._action(self.body, "Åpne matingens kursdata…", self._upstream)
                from circuit_fields import DC_POWER
                self._data_group("Strømforsyning · DC", DC_POWER,
                                 hint="Velg systemjording og midtleder i matingens kursdata.")
                self._data_group("DC-kildemodell", DC_SOURCE)
                self._data_group("Fase–nøytral ved kilden",
                                 (Field("ln_voltage", "Dokumentert spenning L–N (V)", positive=True),))
        if kind in CONVERTS:
            from circuit_fields import groups_for
            for index, (topic, groups) in enumerate(groups_for(project, scope, obj)):
                if index and topic not in ("Nett- og beregningsgrunnlag", "Bypass og feildata"):
                    continue
                for title, group_fields, hint in groups:
                    self._data_group(title, group_fields, title == "Merkedata", hint)
        if kind in ("load", "lamp", "motor", "socket"):
            self._data_group("Lastdata", (LOAD, PF, SOCKET_RATING) if kind == "socket" else (LOAD, PF), True)
            if kind == "motor":
                self._data_group("Motorstart", MOTOR_START)
                self._data_group("Ex-motor · tE", MOTOR)
            if kind == "socket":
                self._data_group("Skjøteledning", EXTENSION)
                self._data_group("Skjøteledning · utkobling", EXTENSION_FAULT)
        if kind == "rcd":
            self._data_group("Jordfeilbryter", (RATING, *RCD_DATA), True)
        if gear_type(kind, data) == "electronic_dc":
            from vern_settings_ui import channel_readouts, ProductSettings

            channel = self._group("Elektronisk vern DC", True)
            for name, value in channel_readouts(data):
                ttk.Label(channel, text=f"{tr(name)} · {value}", wraplength=220).pack(anchor="w")
            for field in electronic_channel_fields(data):
                self._field(channel, field, data.get(field.key))
            if data.get("dc_trip_points"):
                self.product_settings = ProductSettings(channel, data, self._change_product_setting, compact=True)
                self.product_settings.pack(fill="x", pady=(4, 0))
            else:
                ttk.Label(channel, text=tr("Velg vern for å hente kanalinnstillinger og utkoblingstider."),
                          wraplength=220).pack(anchor="w", pady=(5, 0))
            self._data_group("Last og overlastvern", (BASELINE, *PROTECTION))
            self._data_group("Dokumentert total brytetid DC", DC_TRIP)
        elif kind in ("breaker", "motor_protection"):
            if gear_type(kind, data) == "rcbo":
                self._data_group("Jordfeilvern", RCD_DATA)
            inputs = trip_inputs(data, self._effective.get("system"))
            if inputs:
                self._data_group("Verndata", (RATING, *inputs, BASELINE, *PROTECTION), True)
            else:
                from vern_settings_ui import TripSettings

                frame = self._data_group("Verninnstilling", (RATING,), True)
                self.product_settings = TripSettings(frame, data, self._change_product_setting, compact=True)
                self.product_settings.pack(fill="x", pady=(4, 0))
                self._data_group("Last og overlastvern", (BASELINE, *PROTECTION))
            self._data_group("Bryteevne ved trefaset kortslutning", AC_BREAKER)
            self._data_group(
                "Dokumentert AC-brytetid",
                BOUND,
                hint="Angi en produsentgarantert total brytetid for hele strømområdet, inklusive toleranser.",
            )
            self._data_group("DC-utløsepunkt", DC_TRIP)
        if kind == "edge":
            if data.get("kind", "cable") == "cable":
                self._cable_selection(data)
            self._data_group("Kabeldata", (*CABLE, DC_RETURN),
                             data.get("kind") != "wire")
            self._data_group("AC-kabel · trefaset kortslutning", AC_CABLE)
            self._data_group("Feilsløyfe med to ledere", LOOP)
            drop = self._data_group("Krav til spenningsfall", DROP)
            self._drop_scope = tk.StringVar(self)
            self._drop_scope.set(self._scope_state(data.get("local_only_settings", [])))
            cb = ttk.Checkbutton(
                drop,
                text=tr("Grensen gjelder bare denne forbindelsen"),
                variable=self._drop_scope,
                onvalue="yes",
                offvalue="no",
                command=self._change_drop_scope,
            )
            cb.pack(anchor="w", pady=4)
            if self._drop_scope.get() == "mixed":
                cb.state(["alternate"])
            self._hover(
                cb,
                "Begrenser både spenningsfallsgrense og kravreferanse til denne forbindelsen. Etterfølgende kurser arver forrige grense i mateveien.",
            )
            self._data_group("Kortslutning ved kursende · tidskrav", ENDPOINT_TIME)
            self._data_group("Dokumentert brytetid for valgt feiltype", TIME)
            self._data_group("Termisk holdfasthet · faseleder", (*PHASE_WITHSTAND, *DC_ENERGY_RANGE))
            self._data_group("Termisk holdfasthet · PE", PE)
        if kind == "junction_box":
            self._data_group(
                "Koblingsboks",
                (
                    Field("terminals", "Rekkeklemmer og tilkoblinger"),
                    Field("enclosure", "Kapslingsgrad (IP)"),
                    Field("glands", "Nipler og innføringer"),
                ),
            )
        self._data_group(
            "Faser og nøytralleder" if kind == "edge" else "Fasetilkobling",
            (PHASE, *NEUTRAL) if kind == "edge" else (PHASE,),
        )
        self._data_group("Utstyr og sertifikater", META[1:] if kind == "board" else META)
        self._data_group("Jordingsfunksjoner", EARTH)
        self._basis_group(project)
        keys = OBJECT_CHECKS.get(kind, ()) + tuple(
            "earth_" + r.lower() for r in ("PE", "IS", "IE", "FE")
        )
        rules = self._group("Kontrollvalg og referanser")
        for key in keys:
            variable = tk.BooleanVar(self, value=not data.get("skip_" + key, False))
            toggle = ttk.Checkbutton(rules, text=tr(CRITERIA[key]), variable=variable, command=self._mark)
            toggle.pack(anchor="w")
            self._criteria_rows[key] = toggle
            self._skips[key] = variable
            self._field(
                rules,
                Field(key + "_standard", "Standard for denne kontrollen"),
                data.get(key + "_standard"),
            )
            ref_key = key + "_ref"
            if key not in ("drop", "time") and ref_key not in self._fields:
                self._field(
                    rules,
                    Field(ref_key, "Kravgrunnlag · utgave og punkt"),
                    data.get(ref_key),
                )
        if selected:
            self._result_rows(self._group("Kontrollresultater", True), selected)

    def _basis_group(self, project):
        frame = self._group("Prosjekteringsgrunnlag og arv")
        data = self.obj["data"]
        val = self._effective.get("standard")
        if isinstance(val, list):
            val = "; ".join(val)
        ttk.Label(frame, text=tr("Valgte standarder · {standards}", standards=val or tr("Uavklart")), wraplength=215).pack(anchor="w")
        if self.on_norm_basis:
            ttk.Button(frame, text=tr("Åpne normgrunnlag…"), command=self.on_norm_basis).pack(anchor="w", pady=3)
        self._inherit = tk.BooleanVar(self, value=data.get("inherit_settings", True))
        self._inherit.trace_add("write", self._refresh_context)
        ttk.Checkbutton(
            frame,
            text=tr("Arv fra prosjekt og matevei"),
            variable=self._inherit,
            command=self._mark,
        ).pack(anchor="w")
        for field in BASIS:
            if field.key not in self._fields:
                self._field(frame, field, data.get(field.key))
        ttk.Label(
            frame, text=tr("Lokale verdier som kun gjelder dette objektet"), wraplength=220
        ).pack(anchor="w", pady=(6, 0))
        row = ttk.Frame(frame)
        row.pack(fill="x")
        self._local_list = tk.Listbox(
            row, height=4, exportselection=False, selectmode="multiple"
        )
        self._local_list.pack(fill="x", side="left", expand=True)
        scroll = ttk.Scrollbar(row, command=self._local_list.yview)
        scroll.pack(side="right", fill="y")
        self._local_list.configure(yscrollcommand=scroll.set)
        self._local_keys = [f.key for f in BASIS]
        for index, field in enumerate(BASIS):
            self._local_list.insert("end", tr(field.label))
            if field.key in data.get("local_only_settings", []):
                self._local_list.selection_set(index)
        self._local_list.bind("<<ListboxSelect>>", self._sync_local_scope)

    @staticmethod
    def _scope_state(keys):
        states = [key in keys for key in ("drop_limit", "drop_ref")]
        return "yes" if all(states) else "mixed" if any(states) else "no"

    def _sync_local_scope(self, _event=None):
        if self._drop_scope is not None:
            self._drop_scope.set(
                self._scope_state(
                    [self._local_keys[i] for i in self._local_list.curselection()]
                )
            )
        self._mark()

    def _change_drop_scope(self):
        for key in ("drop_limit", "drop_ref"):
            index = self._local_keys.index(key)
            if self._drop_scope.get() == "yes":
                self._local_list.selection_set(index)
            else:
                self._local_list.selection_clear(index)
        self._mark()

    def curve(self):
        if self.on_coordination:
            return self.on_coordination()
        from equipment_library import Library, supplied_profiles
        from time_current import open_circuit_chart
        import sqlite3

        if not self.obj or not self.flush():
            return
        try:
            profiles = Library().all()
        except (OSError, sqlite3.Error):
            profiles = supplied_profiles()
        return open_circuit_chart(
            self, self._last_project, self.selection, profiles, self._last_checks
        )

    def guide(self):
        """Open optional object data entry directly from the drawing."""
        if not self.obj or not self.flush():
            return
        kind = self.obj.get("kind", "edge")
        if kind == "source":
            self._upstream()
            return
        if kind in ("breaker", "motor_protection", "rcd") and self.on_equipment:
            self.on_equipment()
            return
        if self.on_circuit_editor:
            self.on_circuit_editor()
            return
        win = tk.Toplevel(self)
        win.title(tr("{kind} · komponentveiviser", kind=tr(TYPES.get(kind, kind))))
        win.transient(self.winfo_toplevel())
        win.geometry("610x540")
        book = ttk.Notebook(win)
        book.pack(fill="both", expand=True, padx=10, pady=10)
        edited = {}
        widgets = {}
        groups = [("Identitet", (Field("_name", "Navn i tegningen"), Field("tag", "Identifikasjon"), *META))]
        if kind in CONVERTS:
            groups.append(("Omforming", CONVERTER))
        elif kind in ("load", "lamp", "motor", "socket"):
            groups.append(("Last", (LOAD, PF)))
        elif kind == "board":
            groups.append(("Fordeling", (SYSTEM, VOLTAGE, CAPACITY, BOARD_TEMP, BOARD_OPERATOR, BASELINE)))
        elif kind in SWITCHED:
            groups.append(("Kobling", (STATE, RATING, *FEEDTHROUGH)))
        elif kind == "junction_box":
            groups.append(
                (
                    "Tilkobling",
                    (
                        Field("terminals", "Rekkeklemmer og tilkoblinger"),
                        Field("glands", "Nipler og innføringer"),
                        *FEEDTHROUGH,
                    ),
                )
            )
        if kind == "socket":
            groups.extend(
                [("Skjøteledning", EXTENSION), ("Feilutkobling", EXTENSION_FAULT)]
            )
        if kind == "motor":
            groups.extend([("Motorstart", MOTOR_START), ("tE", MOTOR)])
        for title, fields in groups:
            tab = ttk.Frame(book, padding=8)
            book.add(tab, text=tr(title))
            tab.columnconfigure(1, weight=1)
            for i, f in enumerate(fields):
                original = (
                    self.obj.get("name", "")
                    if f.key == "_name"
                    else self.obj["data"].get(f.key)
                )
                f = self._reference_field(f, original)
                var = tk.StringVar(tab, value=f.display(original))
                label = ttk.Label(tab, text=tr(f.label), wraplength=220)
                label.grid(row=i, column=0, sticky="w", pady=4, padx=3)
                entry = guided_input(tab, var, f.key, label=tr(f.label), numeric=f.numeric,
                                     choices=[v for _, v in f.choices] if f.choices else None,
                                     data=self.obj["data"], effective=self._input_context,
                                     suggestions=SUGGESTIONS.get(f.key, ()),
                                     kind=kind, hover_enabled=lambda: self._tooltips_enabled)
                entry.grid(row=i, column=1, sticky="ew", pady=4, padx=3)
                edited[f.key] = (f, var, f.display(original))
                widgets[f.key] = label, entry
        local_fields = {key: row[0] for key, row in edited.items()}
        inactive = set()

        def show_applicable(*_):
            nonlocal inactive
            inactive = inactive_fields(local_fields, lambda k: edited[k][1].get(), kind, self._inherited_network,
                                       self.obj["data"])
            for key, controls in widgets.items():
                for widget in controls:
                    widget.grid_remove() if key in inactive else widget.grid()

            show_missing()

        def show_missing(*_):
            inputs = {k: (f, var, widgets[k][1]) for k, (f, var, _) in edited.items()}
            show_required(inputs, kind, self.obj["data"], self._inherited_network, inactive)

        for key, (_, variable, _) in edited.items():
            variable.trace_add("write", show_applicable if key in CONTEXT_CHOICES else show_missing)
        show_applicable()
        message = tk.StringVar(win)
        bar = ttk.Frame(win, padding=8)
        bar.pack(fill="x")
        ttk.Label(bar, textvariable=message, foreground="#a13224", wraplength=300).pack(
            side="left"
        )

        def apply():
            name = self.obj.get("name", "")
            d = deepcopy(self.obj["data"])
            try:
                for f, var, old in edited.values():
                    if f.key in inactive or old == var.get():
                        continue
                    v = f.read(var.get())
                    if f.key == "_name":
                        name = v or ""
                    elif v is None:
                        d.pop(f.key, None)
                    else:
                        d[f.key] = v
            except ValueError as e:
                message.set(f"{tr(f.label)} · {e}")
                return
            if self.on_apply(self.selection, name, d) is not False:
                win.destroy()

        ttk.Button(bar, text=tr("Lagre"), command=apply).pack(side="right")
        ttk.Button(bar, text=tr("Avbryt"), command=win.destroy).pack(side="right", padx=4)
        win.grab_set()

    @staticmethod
    def _result_rows(group, results):
        for row in results:
            text, color = STATUS.get(row.get("status"), ("Uavklart", "#855e15"))
            ttk.Label(
                group,
                text=f"{tr(row.get('title', ''))} · {tr(text)}",
                wraplength=225,
                foreground=color,
            ).pack(anchor="w", pady=(5, 1))
            ttk.Label(group, text=tr(row.get("detail", "")), wraplength=225).pack(
                anchor="w"
            )

    def _cable_selection(self, data):
        if callable(self.on_cable_table):

            def choose():
                if self.flush():
                    self.on_cable_table()

            ttk.Button(self.body, text=tr("Velg fra kabeltabell…"), command=choose).pack(
                fill="x", pady=(6, 2)
            )
        basis = data.get("cable_basis")
        if isinstance(basis, dict):
            frame = self._group("Valgt kabelgrunnlag", True)
            for key, label in TABLE_FIELDS.items():
                value = basis.get(key)
                if value is not None:
                    if isinstance(value, (int, float)):
                        value = format(value, ".8g").replace(".", ",")
                    ttk.Label(frame, text=f"{tr(label)} · {value}", wraplength=225).pack(
                        anchor="w", pady=1
                    )

    def _change_product_setting(self, key, value):
        """Stage a full profile, retaining other edits until Apply or Revert."""
        from protection_characteristics import SETTING_KEYS

        previous = self._product_draft or self.obj["data"]
        updated = edited_setting(previous, key, value)
        if key == "rating" or key in SETTING_KEYS:
            # Timing evidence entered before this change belonged to the
            # previous setting. It can be re-entered for the new one.
            evidence = affected_trip_fields({key})
            removed = any(k in self._edited or k in previous and k not in updated for k in evidence)
            self._building = True
            try:
                for k, (field, var, _) in self._fields.items():
                    if k in evidence or (k not in self._edited and previous.get(k) != updated.get(k)):
                        var.set(field.display(updated.get(k)))
                        self._edited.discard(k)
            finally:
                self._building = False
            if removed:
                self.on_message(tr("Bekreft utløserdata på nytt etter endring av innstillingen."))
        self._product_draft = updated
        self._mark()
        return updated

    def revert(self):
        """Discard only the current inspector draft."""
        if self._dirty:
            self._dirty = False
            self.show(self._last_project, self.selection, self._last_checks)

    def flush(self):
        """Commit valid edits together. Leave an invalid draft in place and return False."""
        if not self._dirty or self.obj is None:
            return True
        values = deepcopy(self._product_draft or self.obj.get("data", {}))
        name = self.obj.get("name", "")
        entry = None
        label = ""
        try:
            for key, (field, variable, entry) in self._fields.items():
                if key not in self._edited or key in self._inactive:
                    continue
                label = tr(field.label)
                value = field.read(variable.get())
                if key == "_name":
                    name = value or ""
                elif value is None:
                    values.pop(key, None)
                else:
                    values[key] = value
            if self._inherit is not None:
                if self._inherit.get():
                    values.pop("inherit_settings", None)
                else:
                    values["inherit_settings"] = False
                keys = [
                    key
                    for key in values.get("local_only_settings", [])
                    if key not in self._local_keys
                ]
                keys += [self._local_keys[i] for i in self._local_list.curselection()]
                if keys:
                    values["local_only_settings"] = keys
                else:
                    values.pop("local_only_settings", None)
            for key, enabled in self._skips.items():
                if key + "_standard" in self._inactive:
                    continue
                if enabled.get():
                    values.pop("skip_" + key, None)
                else:
                    values["skip_" + key] = True
        except ValueError as exc:
            message = f"{label}: {exc}"
            self._error.set(message)
            self.on_message(message)
            entry.focus_set()
            return False
        kind = "edge" if self.selection[0] == "edge" else self.obj["kind"]
        notice = review_input_change(kind, self._product_draft or self.obj["data"], values, self._edited)
        self._dirty = False
        try:
            if kind in ("source", "board"):
                from upstream import edit_network_fields
                before = self.obj["data"]
                patch = {k: values.get(k) for k in before.keys() | values.keys() if before.get(k) != values.get(k)}
                values = edit_network_fields(before, patch, is_source=kind == "source", effective=self._effective)
            if kind == "edge":
                from cable_table import update_cable_route
                values = update_cable_route(self._cable_project, self.obj, self.obj["data"], values, self._edited)
            accepted = self.on_apply(self.selection, name, values)
        except ValueError as exc:
            self._error.set(str(exc))
            self.on_message(str(exc))
            accepted = False
        if accepted is False:
            self._dirty = True
            return False
        self._error.set("")
        self._edited.clear()
        self.apply_button.state(["disabled"])
        self.revert_button.state(["disabled"])
        if notice:
            self.on_message(tr(notice))
        return True
