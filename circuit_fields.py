"""Native circuit-property tabs. Each field edits a single selected drawing object."""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, replace
from math import isfinite
from tkinter import ttk

from localization import tr

from board_overview import board_summary, board_supply
from component_forms import (CONTEXT_CHOICES, SUGGESTIONS, inactive_fields, inherited_network,
                             refresh_inheritance, show_required, switch_state_field)
from native_layout import ScrollableForm, field_label_width, ui_font
from cable_catalog import GENERAL, CUSTOM, WIRE_A1, WIRE_B1, GROUPS, WIRE_GROUPS, rating_issue
from cable_table import cable_network, course_installation, rating_context, rating_product, select_installed_cable
from equipment_types import gear_type
from field_guidance import fill_iec_overload, guided_input, inherited_context, reference_options
from engineering import resolve_settings
from shock_protection import IT_SECOND_BONDING, METHODS as SHOCK_METHODS, NODE_KINDS as SHOCK_NODE_KINDS, TITLE as SHOCK_TAB
from inspector import (
    AC_BREAKER,
    AC_CABLE,
    AC_SOURCE,
    BASELINE,
    BOARD_OPERATOR,
    BOARD_TEMP,
    BASIS,
    BOUND,
    CRITERIA,
    OBJECT_CHECKS,
    CABLE,
    CAPACITY,
    CONVERTER,
    DC_SOURCE,
    DC_RETURN,
    DC_ENERGY_RANGE,
    DC_TRIP,
    DROP,
    EARTH,
    EDGE_KIND,
    ENDPOINT_TIME,
    EXTENSION,
    FEEDTHROUGH,
    I2_RULES,
    LOAD,
    LOOP,
    META,
    MOTOR,
    MOTOR_START,
    NEUTRAL,
    PE,
    PF,
    PHASE,
    PHASE_WITHSTAND,
    PROTECTION,
    RATING, RCD_DATA,
    SOCKET_RATING,
    STATE,
    SYSTEM,
    TIME,
    TRIP_SETTING,
    VOLTAGE,
    Field,
    electronic_channel_fields,
    trip_inputs,
)

F = Field
ENDPOINT_TAB = "Kortslutning ved kursende"


def positive(key, label):
    return F(key, label, positive=True)


def nonnegative(key, label):
    return F(key, label, minimum=0)


def fraction(key, label):
    return F(key, label, positive=True, maximum=1)


def choice(key, label, options):
    return F(key, label, choices=(("", "Ikke angitt"), *options))


class SignedNumber(Field):
    """Finite decimal input with either sign, for angle and temperature."""

    def read(self, raw):
        text = raw.strip()
        if not text:
            return None
        try:
            value = float(text.replace(",", "."))
        except ValueError:
            raise ValueError(tr("Skriv inn et tall.")) from None
        if not isfinite(value):
            raise ValueError(tr("Skriv inn et endelig tall."))
        return value


class PositiveCount(Field):
    """Counts represent physical circuits and supports, so fractional input is invalid."""

    def read(self, raw):
        value = super().read(raw)
        if value is None:
            return None
        if not value.is_integer():
            raise ValueError(tr("Oppgi et helt antall."))
        return int(value)


@dataclass(frozen=True)
class _DefaultOnFlag(Field):
    asserted: bool = True

    def display(self, value):
        return "off" if value is self.asserted else "on"

    def read(self, raw):
        return self.asserted if raw == "off" else None


METHOD_E_LABEL = "E · Flerleder i luft (inkl. stige)"
E_ROUTE_FIELDS = (
    PositiveCount("cable_e_circuits", "Flest kurser per bro eller stige", minimum=1),
    choice("cable_e_spacing", "Avstand mellom kabler", (
        ("Uten avstand", "Uten avstand"), ("Med avstand", "Med avstand (mål uavklart)"),
        ("Minst én kabeldiameter", "Minst én kabeldiameter"))),
    choice("cable_e_support", "Føring", tuple((v, v) for v in
           ("Stiger, knekter mm.", "Perforert kabelbro", "Uperforert kabelbro", "Annen føring / flere lag"))),
    PositiveCount("cable_e_trays", "Antall broer / stiger", minimum=1),
    choice("cable_e_clearance", "Avstand til vegg og mellom broer", (
        ("Tabellavstand bekreftet", "≥ 20 mm til vegg, ≥ 300 mm mellom broer"),)),
)
CABLE_PRIMARY_KEYS = {
    "length", "installation", "ambient_temp", "cable_grouping", "cable_extra_factor",
    *(f.key for f in E_ROUTE_FIELDS),
}


def cable_field_initial(key, data):
    """Preserve older snapshots and the factor identity without creating a project override."""
    value = data.get(key)
    if value is not None:
        return value
    route = course_installation(data)
    if route.get(key) is not None:
        return route[key]
    if key == "cable_extra_factor":
        return 1
    return None


FREQ = positive("frequency", "Frekvens (Hz)")
EARTHING = F("earthing", "Fordelingssystem")
DESIGN = F("design_basis", "Grunnlag for dimensjonering")
REFS = (F("course_no", "Kursnummer"), F("terminal_ref", "Klemme / rekkeklemme"))
POWER = positive("rated_kva", "Merkeytelse Sn (kVA)")
OUTPUT_NETWORK = (
    F("output_earthing", "Fordelingssystem på utgangen"),
    positive("output_ln_voltage", "Spenning fase–nøytral (V)"),
    choice(
        "output_network_neutral",
        "Nøytralleder på utgang",
        (("N", "N"), ("PEN", "PEN"), ("none", "Ingen")),
    ),
    choice(
        "output_network_secondary",
        "Viklingskobling på utgang",
        (("Y", "Stjerne (Y)"), ("D", "Trekant (D)"), ("Z", "Sikksakk (Z)")),
    ),
)
APPARATUS = (META[0], META[1], META[2], F("order_code", "Bestillingsnummer"), META[-1])
MATERIAL = (
    F("enclosure", "Kapslingsgrad (IP)"),
    F("enclosure_material", "Kapslingsmateriale"),
    F("busbar_material", "Samleskinnemateriale"),
    F("terminals", "Klemmetype / utførelse"),
)
UPS_NAMEPLATE = (
    POWER,
    positive("ups_rated_kw", "Nominell aktiv utgangseffekt (kW)"),
    positive("ups_dc_voltage", "Batteriets nominelle DC-spenning (V)"),
    positive("ups_runtime_min", "Dokumentert autonomitid (min)"),
    F("ups_mode_ref", "Last og driftsbilde ved oppgitt autonomi"),
)
UPS_SWITCH = (
    F("ups_static_switch", "Statisk omløpsbryter · type / TAG"),
    positive("ups_bypass_voltage", "Bypass · nominell spenning (V)"),
    positive("ups_bypass_frequency", "Bypass · nominell frekvens (Hz)"),
    choice(
        "ups_bypass_mode",
        "Dokumentert bypassstilling",
        (
            ("available", "Tilgjengelig"),
            ("supplying", "Forsyner lasten"),
            ("inhibited", "Sperret"),
            ("absent", "Ikke installert"),
        ),
    ),
    positive("ups_static_rated_a", "Statisk bryter · merkestrøm (A)"),
    nonnegative("ups_transfer_ms", "Oppgitt omkoblingstid (ms)"),
    F("ups_bypass_ref", "Dokument og driftsbilde for bypass"),
)
UPS_WITHSTAND = (
    positive("ups_static_i2t", "Statisk bryter · tålt I²t (A²s)"),
    positive("ups_static_withstand_a", "Statisk bryter · tålestrøm (A RMS)"),
    positive("ups_static_withstand_s", "Varighet ved tålestrøm (s)"),
    F("ups_withstand_ref", "Datablad og vilkår for tåleevne"),
)
UPS_FAULT = (
    positive("ups_short_current_a", "Korttidsstrøm ved feil (A)"),
    positive("ups_short_duration_s", "Varighet for korttidsstrøm (s)"),
    positive("ups_long_current_a", "Langtidsstrøm ved feil (A)"),
    positive("ups_long_duration_s", "Varighet for langtidsstrøm (s)"),
    F("ups_fault_ref", "Kilde, feiltype og driftsbilde"),
)
UPS_OVERLOAD = (
    positive("ups_overload_pct", "Overlast i prosent av merkeverdi (%)"),
    positive("ups_overload_duration_s", "Tillatt varighet ved overlast (s)"),
    F("ups_overload_ref", "Merkegrunnlag, betingelser og dokument"),
)
TRANSFORMER = (
    POWER,
    F("transformer_group", "Koblingsgruppe, f.eks. Dyn11"),
    positive("transformer_uk_pct", "Relativ kortslutningsspenning uk (%)"),
    nonnegative("transformer_ur_pct", "Resistiv komponent ur (%)"),
    nonnegative("transformer_ux_pct", "Reaktiv komponent ux (%)"),
    F("transformer_ref", "Prøverapport / merkeskilt"),
)
GENERATOR = (
    POWER,
    positive("generator_kw", "Merkeeffekt Pn (kW)"),
    fraction("generator_pf", "Merkeeffektfaktor cos φ"),
    positive("generator_xdpp", "Subtransient reaktans xd″ (%)"),
    F("generator_ref", "Datablad / prøverapport"),
)


# A connected feeder is selectable by drawing ID. Persist the ID, never its display name.
def feed_choices(project, own_id, current):
    nodes = {n["id"]: n for n in project["nodes"]}
    incoming = {e["source"] for e in project["edges"] if e["target"] == own_id}
    kinds = {
        "source",
        "board",
        "ups",
        "transformer",
        "inverter",
        "breaker",
        "switch",
        "bus_tie",
        "motor_protection",
        "rcd",
        "junction",
        "junction_box",
        "contactor",
    }
    permitted = [
        n for n in project["nodes"] if n["id"] != own_id and n["kind"] in kinds
        and (not incoming or n["id"] in incoming)
    ]
    rows = [
        (n["id"], f"{n.get('data', {}).get('tag') or n['name']}  [{n['id']}]")
        for n in permitted
    ]
    if isinstance(current, str) and current and current not in {key for key, _ in rows}:
        label = tr("Utenfor valgbare matinger") if current in nodes else tr("Slettet referanse")
        rows.append((current, f"{label}  [{current}]"))
    return sorted(rows, key=lambda item: (item[0] not in incoming, item[1].casefold()))


class PsuCount(PositiveCount):
    def display(self, value):
        return super().display(1 if value in (None, "") else value)


DC_POWER = (
    positive("dc_set_voltage", "Innstilt spenning Uinn (V)"),
    PsuCount("dc_psu_count", "Antall PSU-er i parallell", minimum=1),
    positive("dc_bank_current_a", "Tilgjengelig strøm totalt (A)"),
    F("dc_bank_ref", "Dokumentasjon av kapasitet"),
)


def source_network_groups(data, effective, *, include_type):
    from dc_supply import DC_GROUND, DC_SCHEMES, MID_CONDUCTOR
    from upstream import (CUSTOM, GROUND, NETWORK_PRESETS, NEUTRALS, PAIRS, SCHEMES,
                          SECONDARY, SOURCE_TYPES, source_kind)
    model = {**effective, **data}
    kind = source_kind(model)
    system = model.get("system")
    dc = kind == "dc"
    profile = F("network_profile", "Nettsystem · forhåndsvalg", choices=(("", CUSTOM), *(
        (name, name) for name, preset in NETWORK_PRESETS.items() if (preset["system"] == "DC") == dc
    )))
    schemes = DC_SCHEMES if dc else SCHEMES
    inputs = []
    if include_type:
        inputs.append(F("source_type", "Type foranliggende nett", choices=tuple(SOURCE_TYPES.items())))
    inputs.append(profile)
    if not include_type:
        inputs.append(SYSTEM)
    elif not dc:
        inputs.append(replace(SYSTEM, choices=tuple(v for v in SYSTEM.choices if v[0] != "DC")))
    inputs.append(replace(VOLTAGE, label="Nominell spenning Un (V)") if dc else VOLTAGE)
    if not dc:
        inputs.append(FREQ)
    inputs.extend((choice("earthing", "Fordelingssystem", tuple((v, v) for v in schemes)), STATE))
    groups = [("Mating ved tilkoblingspunktet", tuple(inputs), "")]
    if dc:
        groups.append(("Strømforsyning · DC", DC_POWER,
                       "Uinn følger Un når feltet er tomt. Oppgi dokumentert kontinuerlig strøm for hele "
                       "forsyningen, med eventuell lastdeling og reserve."))
        conductors = [
            choice("network_ground", "Systemjording ved kilden", tuple(
                (key, label) for key, label in DC_GROUND.items() if key != "pole" or model.get("network_ground") == key)),
            choice("dc_mid_conductor", "Midtleder", tuple(MID_CONDUCTOR.items())),
        ]
    else:
        ground_keys = ("", "isolated", "impedance", "neutral")
        conductors = [F("network_ground", "Systemjording ved kilden", choices=tuple((v, GROUND[v]) for v in ground_keys))]
        conductors.append(F("network_neutral", "Fremført nøytral- eller PEN-leder", choices=tuple(NEUTRALS.items())))
        if system == "AC1":
            conductors.append(F("network_pair", "Lederpar", choices=tuple(PAIRS.items())))
        elif kind == "generator":
            conductors.append(F("network_secondary", "Generatorviklingens kobling", choices=tuple(SECONDARY.items())))
        else:
            conductors.extend((F("network_secondary", "Sekundærviklingens kobling", choices=tuple(SECONDARY.items())),
                               F("network_vector_group", "Transformatorens koblingsgruppe")))
        if model.get("network_neutral") not in ("none",) and model.get("network_pair") != "LL":
            conductors.append(positive("ln_voltage", "Dokumentert spenning L–N (V)"))
    groups.append(("Jording og lederføring", tuple(conductors),
                   "PE er beskyttelsesleder. Beregningene gjelder L+ til L−, uavhengig av midtleder." if dc else ""))
    if kind == "generator":
        groups.insert(1, ("Generatorens merkeplate", GENERATOR, ""))
    return groups


def _shock_groups(scope):
    yes_no = (("yes", "Bekreftet"), ("no", "Ikke oppfylt"))
    earth = (("isolated", "Isolert fra jord"), ("earthed", "Jordet"))
    groups = [
        ("Beskyttelsesmetode", (choice("shock_method", "Valgt metode", tuple(
            (key, item[0]) for key, item in SHOCK_METHODS.items())),),
         "Velg metode for dette objektet. En last kan ha en egen metode, også når den er koblet til en stikkontakt."),
        ("Berørbare ledende deler", (
            choice("shock_metal", "Berørbare ledende deler", (("absent", "Ingen"),
                   ("isolated", "Berørbare, men isolert"), ("present", "Utsatte ledende deler"))),
            choice("shock_bonding", "Utjevnings- / beskyttelsesforbindelse", (("via_pe", "Via kursens PE"),
                   ("separate", "Egen forbindelse"), ("none", "Ingen forbindelse"))),
            F("shock_bonding_ref", "Dokumentasjon av forbindelse eller isolasjon"),
        ), "Vurder berørbare deler på hvert apparat eller i hver avslutning. Registrer den faktiske forbindelsen."),
    ]
    if scope == "edge":
        groups.insert(1, ("Kursens beskyttelsesleder", (
            choice("shock_pe", "PE-kontinuitet", yes_no),
            F("shock_pe_ref", "Dokumentasjon av PE-forbindelse"),
        ), "Oppgi kontinuitet av beskyttelsesveien for denne forbindelsen. Utjevning av utstyret registreres på utstyret."))
    groups.extend((
        (SHOCK_METHODS["ads"][0], (
            choice("shock_ads_mode", "Jordfeilutkobling med", (("overcurrent", "Overstrømsvern"), ("rcd", "Jordfeilvern"))),
            F("shock_ads_device_id", "Vern som kobler ut"), F("shock_ads_source_id", "Kilde / omformerutgang"),
            F("shock_ads_case", "Driftsbilde"),
            positive("shock_ads_time_s", "Øvre total utkoblingstid ved jordfeil (s)"),
            positive("shock_ads_limit_s", "Største tillatte utkoblingstid ved jordfeil (s)"),
            F("shock_ads_ref", "Dokumentert jordfeilstudie for kursen"),
            F("shock_ads_rule_ref", "Krav og avsnitt for jordfeilutkobling"),
            positive("shock_ads_tt_ra_ohm", "TT med jordfeilvern · Rₐ (Ω)"),
            positive("shock_ads_tt_ul_v", "TT med jordfeilvern · Uₗ (V)"),
            choice("shock_ads_it_first", "IT · Beskyttelse ved første jordfeil", yes_no),
            F("shock_ads_it_first_ref", "IT · Berøringsspenning, varsling eller utkobling ved første jordfeil"),
            choice("shock_ads_it_second_bonding", "IT · Jordingsutførelse ved andre jordfeil",
                   tuple((key, label.capitalize()) for key, label in IT_SECOND_BONDING.items())),
        ), "Studien må dekke grunnbeskyttelse og feilbeskyttelse, minste jordfeil og vilkår for aktivt nett. "
           "For TT med jordfeilvern omfatter den jordelektrode og berøringsspenning. "
           "For IT dokumenteres første jordfeil særskilt. Utkoblingstiden og tidsgrensen gjelder andre "
           "jordfeil på en annen spenningsførende leder, med dokumentert jordingsutførelse."),
        (SHOCK_METHODS["insulation"][0], (
            choice("shock_insulation", "Utførelse med dobbel eller forsterket isolasjon", yes_no),
            F("shock_insulation_ref", "Produkt- eller installasjonsgrunnlag"),
        ), "Kontroller hele den aktuelle utførelsen etter avsnitt 412. Oppgi grunnlag for isolasjon og eventuelle kapslinger."),
        (SHOCK_METHODS["separation"][0], (
            choice("shock_separation", "Skillekilde og adskillelse fra andre kretser", yes_no),
            choice("shock_separation_earth", "Spenningsførende deler mot jord", earth),
            F("shock_separation_ref", "Dokumentasjon av kilde og gjennomføring"),
        ), "Avsnitt 413 gjelder én forbruker. Dokumenter skillekilden og den sekundære kretsen helt frem til forbrukeren."),
    ))
    for method in ("selv", "pelv"):
        groups.append((SHOCK_METHODS[method][0], (
            choice(f"shock_{method}", "Sikker strømkilde og beskyttende adskillelse", yes_no),
            choice(f"shock_{method}_earth", "Spenningsførende deler mot jord", earth),
            choice(f"shock_{method}_dc", "Rippelfri ved likespenning", yes_no),
            F(f"shock_{method}_ref", "Kilde, krets, kontakter og bruksvilkår"),
        ), "Dokumenter utførelse og eventuell lavere spenningsgrense for bruksstedet etter avsnitt 414."))
    return groups


def groups_for(project, scope, obj):
    tabs = _groups_for(project, scope, obj)
    if scope == "edge" or obj["kind"] in SHOCK_NODE_KINDS:
        index = next((i for i, (title, _) in enumerate(tabs) if title == "Dokumentasjon"), len(tabs))
        tabs.insert(index, (SHOCK_TAB, _shock_groups(scope)))
    if scope == "node" and obj["kind"] not in ("board", "source", "ups", "transformer", "vfd", "inverter"):
        tabs.insert(1, ("Forsyning", [("Spenning og strømforsyning", (SYSTEM, VOLTAGE, FREQ, EARTHING),
                                      "Tomme felt følger prosjektet og mateveien.")]))
    return tabs


def _groups_for(project, scope, obj):
    """Return tabs of small, independently titled field groups for the chosen symbol."""
    data = obj["data"]
    kind = "edge" if scope == "edge" else obj["kind"]
    documentation = (
        "Dokumentasjon",
        [
            ("Utstyr og kildedata", APPARATUS, ""),
            ("Sertifikat og Ex-merking", META[3:6], ""),
            ("Jordingsfunksjoner", EARTH, ""),
        ],
    )
    basis = ("Prosjekteringsdokument", (DESIGN,), "")
    phase = ("Fasetilkobling", (PHASE,), "Tom verdi følger mateveien.")
    course = ("Kurs og tilkobling", REFS, "")
    if kind == "board":
        return [
            ("Fordeling", [
                ("Data for fordelingen", (META[0], CAPACITY, BOARD_TEMP, BOARD_OPERATOR, BASELINE),
                 "Oppgi 0 A for eksisterende last når alle lastene er tegnet."),
                ("Nettdata", (SYSTEM, VOLTAGE, EARTHING, FREQ, replace(PHASE, label="Fasekobling")), ""),
            ]),
            ("Fordelingsdata", [
                course,
                ("Utførelse", (F("board_type", "Fordelingens funksjon"), *MATERIAL), ""),
                ("Dimensjoneringsgrunnlag", (
                    DESIGN, F("baseline_ref", "Grunnlag for eksisterende belastning"),
                    fraction("design_demand_factor", "Oppgitt samtidighetsfaktor (0–1)"),
                ), "Strømberegningen bruker de modellerte lastene. Her kan du dokumentere lastlistens samtidighetsfaktor."),
            ]),
            ("Dokumentasjon", [("Utstyr og kildedata", APPARATUS[1:], ""), *documentation[1][1:]]),
        ]
    if kind in ("ups", "transformer", "vfd", "inverter"):
        title = {
            "ups": "UPS",
            "transformer": "Transformator",
            "vfd": "Frekvensomformer",
            "inverter": "Vekselretter",
        }[kind]
        transformer = kind == "transformer"
        primary_voltage = replace(VOLTAGE, label="Primærspenning U1 (V)" if transformer else "Inngangsspenning (V)")
        secondary_voltage = replace(CONVERTER[5], label="Sekundærspenning U2 (V)" if transformer else "Utgangsspenning (V)")
        input_system = SYSTEM
        output_system = CONVERTER[4]
        if transformer:
            # Incompatible existing choices remain readable until the designer corrects them.
            input_system = replace(SYSTEM, choices=tuple(opt for opt in SYSTEM.choices
                if opt[0] != "DC" or data.get("system") == "DC"))
            output_system = replace(output_system, choices=tuple(opt for opt in SYSTEM.choices
                if opt[0] != "DC" or data.get("output_system") == "DC"))
            rating = TRANSFORMER[:2]
        elif kind == "ups":
            rating = UPS_NAMEPLATE[:2]
        else:
            rating = (POWER, positive("drive_rated_a", "Nominell utgangsstrøm (A)"))
        main_groups = [
            ("Merkedata", rating, ""),
            ("Primærside" if transformer else "Inngang", (input_system, primary_voltage, FREQ), ""),
            ("Sekundærside" if transformer else "Utgang", (output_system, secondary_voltage, CONVERTER[6], OUTPUT_NETWORK[0]), ""),
        ]
        if transformer:
            main_groups.append(("Kortslutningsspenning", TRANSFORMER[2:5], ""))
        details = [
            ("Belastning på inngangen", CONVERTER[:4], ""),
            ("Utgangens lederføring", (OUTPUT_NETWORK[2], OUTPUT_NETWORK[1], OUTPUT_NETWORK[3], CONVERTER[7]), ""),
            ("Kortslutningsdata på utgangen · AC", AC_SOURCE, ""),
            course,
        ]
        if not transformer or data.get("output_system") == "DC":
            details.append(("Kortslutningsdata på utgangen · DC", DC_SOURCE, ""))
        if transformer:
            details.append(("Transformatorens dokumentasjon", TRANSFORMER[-1:], ""))
        if kind == "ups":
            details.append(("Batteri og autonomitid", UPS_NAMEPLATE[2:], ""))
        tabs = [(title, main_groups), ("Nett- og beregningsgrunnlag", details)]
        if kind == "ups":
            links = [
                choice(key, label, feed_choices(project, obj["id"], data.get(key)))
                for key, label in (
                    ("ups_rectifier_feed_id", "Likeretterens mating i tegningen"),
                    ("ups_bypass_feed_id", "Omløpsmating i tegningen"),
                )
            ]
            tabs.append(
                (
                    "Bypass og feildata",
                    [
                        (
                            "Matinger og statisk bryter",
                            (*links, *UPS_SWITCH),
                            "Velg de to direkte tilkoblingene i tegningen. I Driftsscenario kan du velge hvilken inngang som forsyner lasten.",
                        ),
                        ("Belastning i bypassdrift", (
                            fraction("ups_bypass_efficiency", "Virkningsgrad gjennom bypass η"),
                            fraction("ups_bypass_pf", "Effektfaktor ved bypassmatingen"),
                            nonnegative("ups_charger_kw", "Likeretter i bypass · inntatt effekt (kW)"),
                            fraction("ups_charger_pf", "Likeretter i bypass · effektfaktor"),
                            F("ups_charger_ref", "Dokumentgrunnlag for lading og hjelpekraft"),
                        ), "Velg aktiv matevei i Driftsscenario. Ladeeffekt gjelder bare når likeretteren er spenningssatt."),
                        ("Tåleevne", UPS_WITHSTAND, ""),
                        (
                            "Feilstrøm fra vekselretter",
                            UPS_FAULT,
                            "Registrerte apparatdata. Dynamisk strømbegrensning og overgang til bypass krever egen verifikasjon.",
                        ),
                        ("Overlast", UPS_OVERLOAD, ""),
                    ],
                )
            )
        return [*tabs, documentation]
    if kind == "edge":
        if data.get("kind", "cable") == "wire":
            return [
                (
                    "Forbindelse",
                    [("Intern forbindelse", (EDGE_KIND, PHASE, *REFS), ""), basis],
                )
            ]
        method = (data.get("cable_basis") or {}).get("method")
        methods = (WIRE_A1, WIRE_B1) if method == "PVC70" else (
            (GENERAL, CUSTOM) if method == "B4" else (GENERAL, WIRE_A1, WIRE_B1, CUSTOM))
        groups = tuple(WIRE_GROUPS) if method == "PVC70" else GROUPS if method == "B4" else (*GROUPS, *WIRE_GROUPS)
        route = course_installation(data)
        ac = resolve_settings(project, scope, obj["id"]).get("system") != "DC"
        endpoint = [(ENDPOINT_TAB, [
            ("Kobling og tidskrav", (PHASE, *ENDPOINT_TIME),
             "Velg faktisk fasetilkobling. Angi tidskravet for kortslutning mellom strømførende ledere ved kabelenden."),
            ("Impedans for hel feilsløyfe", LOOP,
             "Velg L–L eller L–N fra rapporten. R og X gjelder tur og retur. L–PE brukes ved jordfeil. "
             "Bruk kildens kortslutningsdata for samme feiltype og dokumenter mateveien fram til denne kabelen."),
            ("Faseledernes impedans", AC_CABLE,
             "Resistans per fase gjelder én leder. I kabeltabellen kan du velge et produkt med dokumenterte kald- og varmverdier."),
            ("Nøytralleder", NEUTRAL,
             "Bekreft lik impedans bare for dokumentert like ledere. En egen sløyfe med varm og kald motstand kan også oppgis."),
            ("Faselederens termiske holdfasthet", PHASE_WITHSTAND,
             "k avhenger av ledermateriale, isolasjon og temperaturgrenser. I²t hentes fra verndokumentasjonen."),
        ])] if ac else [(ENDPOINT_TAB, [
            ("Kortslutningskrav mellom DC-polene", ENDPOINT_TIME,
             "Angi største tillatte brytetid for kortslutning mellom DC-polene ved enden av denne kabelen."),
            ("Tur- og returleder", (DC_RETURN, CABLE[-1]),
             "Dokumenter lederføringen og resistiviteten ved dimensjonerende feiltemperatur. "
             "Kilden må ha minimumsspenning og maksimal indre resistans."),
            ("Dokumentasjon av vedvarende DC-feilstrøm", tuple(
                f for f in TIME if f.key in ("time_device_id", "time_case", "time_source_ref")),
             "Velg vernet og driftsbildet som dokumenterer at feilstrømmen opprettholdes frem til utkobling."),
            ("Lederens termiske holdfasthet", (*PHASE_WITHSTAND, *DC_ENERGY_RANGE), "Angi dokumentert Ik,maks ved kabelstart for dette driftsbildet og øvre DC-energi for hele feilområdet."),
        ])]
        def route_choice(key, title, available):
            existing = route.get(key)
            items = list(available)
            if key == "installation":
                items.append("E")
            if existing and existing not in items:
                items.append(existing)
            options = [(value, METHOD_E_LABEL if key == "installation" and value == "E" else value)
                       for value in items]
            return F(key, title, choices=(("", "Fra matevei eller kabeltabell"), *options))
        return [
            (
                "Kabel",
                [
                    ("Forlegning", (
                        CABLE[0],
                        route_choice("installation", "Forlegningsmåte", methods),
                        SignedNumber("ambient_temp", "Omgivelsestemperatur (°C)"),
                        route_choice("cable_grouping", "Gruppering", groups),
                        positive("cable_extra_factor", "Annen korreksjonsfaktor"),
                        *E_ROUTE_FIELDS,
                    ), ""),
                    ("Tilkobling", REFS, ""),
                ],
            ),
            *endpoint,
            (
                "Manuelle kabeldata",
                [
                    ("Overstyrt korreksjonsfaktor", (
                        positive("cable_factor", "Samlet korreksjonsfaktor (egen)"),
                        F("cable_factor_ref", "Grunnlag for egen faktor"),
                    ), "Samlet faktor erstatter tabellens temperatur- og grupperingsfaktorer. Oppgi dokumentgrunnlaget."),
                    (
                        "Faseledere",
                        (
                            EDGE_KIND,
                            *CABLE[1:-1],
                            F(
                                "ampacity_ref",
                                "Datablad og installasjonsgrunnlag for Iz",
                            ),
                        ),
                        "Manuell endring av ledertverrsnitt eller Iz kan oppheve koblingen til kataloggrunnlaget.",
                    ),
                    *([] if ac else [("Nøytralleder", NEUTRAL, "")]),
                    ("Beskyttelsesjordleder (PE)", PE, ""),
                    basis,
                ],
            ),
            (
                "Kabelkontroll",
                [
                    ("Overbelastningsbeskyttelse", I2_RULES,
                     "Velg det generelle IEC-kravet eller angi et dokumentert krav for denne kabelen. Tomme felt følger mateveien."),
                    ("Spenningsfall", DROP, ""),
                    ("Dokumentert brytetid for valgt feiltype", TIME if ac else tuple(
                        f for f in TIME if f.key not in ("time_case", "time_device_id", "time_source_ref")),
                     "Velg feiltype, vern og driftsbilde som dokumentet gjelder. Kravet ved kursenden angis under «Kortslutning ved kursende»."
                     if ac else "Velg DC og driftsbildet som gjelder for det dokumenterte tidsgrunnlaget."),
                    (
                        "Samkjøring ved tomgang",
                        (
                            nonnegative(
                                "mesh_op_r_km",
                                "Stasjonær lederresistans ved tomgang (Ω/km)",
                            ),
                        ),
                        "Kabelens lengde, reaktans og dokumentasjon må også være angitt.",
                    ),
                ],
            ),
        ]
    if kind == "rcd":
        return [("Jordfeilbryter", [("Merkedata", (RATING, *RCD_DATA, STATE), ""), course, basis]), documentation]
    if gear_type(kind, data) == "electronic_dc":
        return [
            ("Vern", [
                ("Utgangskanal", (*electronic_channel_fields(data), STATE),
                 "" if data.get("dc_trip_points") else "Velg vern for å hente kanalinnstillinger og utkoblingstider."),
                course,
            ]),
            ("Utløsedata", [
                ("Dokumentert total brytetid DC", DC_TRIP,
                 "Produsentens terskeltider alene dokumenterer ikke total brytetid. Oppgi grunnlag for aktuell polkobling."),
                ("Konvensjonell utløsestrøm", PROTECTION, ""),
                basis,
            ]),
            documentation,
        ]
    if kind in ("breaker", "motor_protection"):
        return [
            (
                "Vern",
                [
                    (
                        "Verninnstilling",
                        (RATING, *TRIP_SETTING, *(RCD_DATA if gear_type(kind, data) == "rcbo" else ()), STATE),
                        "",
                    ),
                    ("Bryteevne", AC_BREAKER, ""),
                    ("DC-utløsepunkt", DC_TRIP,
                     "Oppgi garantert total brytetid for den aktuelle DC-spenningen og dokumentert polkobling."),
                    course,
                ],
            ),
            (
                "Utløsedata",
                [
                    ("Konvensjonell utløsestrøm", tuple(
                        f for f in PROTECTION if f.key != "i2_setting_a" or data.get("adjustable_ir")
                        or data.get("ir_a") is not None or data.get("i2_setting_a") is not None),
                     "Dokumenterte prøveverdier hentes automatisk for støttede automatsikringer. "
                     "Her kan du registrere produsentens verdier for en annen utløserspesifikasjon."),
                    (
                        "Garantert AC-brytetid",
                        BOUND,
                        "Oppgi produsentens største totale brytetid for hele angitte strømområdet.",
                    ),
                    basis,
                ],
            ),
            documentation,
        ]
    if kind in ("load", "lamp", "motor", "socket"):
        groups = [
            (
                "Data for belastningen",
                (LOAD, PF, PHASE, SOCKET_RATING) if kind == "socket" else (LOAD, PF, PHASE),
                "",
            ),
            course,
        ]
        if kind == "motor":
            motor_group = ("Motorstart", (*MOTOR_START, F("mesh_motor_ref", "Motorbidrag i samkjøring · vurderingsreferanse")),
                          "Ved samkjøring må grunnlaget for utelatt motorbidrag dekke begge feiltilfellene.")
            extra = [("Motorstart", [motor_group]), ("Ex-motor", [("Termisk beskyttelse", MOTOR, "")])]
        elif kind == "socket":
            extra = [("Skjøteledning", [("Dimensjonering", EXTENSION, "")])]
        else:
            extra = []
        documentation[1].insert(0, basis)
        return [("Last", groups), *extra, documentation]
    if kind == "source":
        from upstream import parallel_source
        effective = resolve_settings(project, "node", obj["id"])
        fields = source_network_groups(data, effective, include_type=True)
        tabs = [("Mating", fields)]
        if parallel_source(project, obj, effective):
            tabs.append((
                "Parallelle kilder",
                [
                    (
                        "Subtransient kildeekvivalent",
                        (
                            F(
                                "mesh_source_ref",
                                "Uavhengig kildeekvivalent · dokument og driftsbilde",
                            ),
                            AC_SOURCE[1],
                            AC_SOURCE[2],
                            AC_SOURCE[3],
                            AC_SOURCE[4],
                            AC_SOURCE[5],
                            positive("ac_cmax", "Høyeste spenningsfaktor E″/Un"),
                            positive("ac_cmin", "Laveste spenningsfaktor E″/Un"),
                        ),
                        (
                            "Angi positivfølgeimpedans for denne kilden alene, ved maks- og minfeil. "
                            "Grunnlaget skal dekke synkront samkjørte kilder, felles fasesekvens og motorbidrag."
                        ),
                    ),
                    (
                        "Stasjonær tomgangsmodell",
                        (
                            nonnegative("mesh_op_r", "Stasjonær kilderesistans R (Ω)"),
                            nonnegative("mesh_op_x", "Stasjonær kildereaktans X (Ω)"),
                            positive("mesh_op_e", "Indre linjespenning E (V RMS)"),
                            SignedNumber(
                                "mesh_op_angle", "Fasevinkel mot felles referanse (°)"
                            ),
                            F(
                                "mesh_op_ref",
                                "Stasjonær tomgangsmodell · dokumentreferanse",
                            ),
                        ),
                        "Verdiene gjelder sirkulasjonsstrøm uten forbrukslast ved angitt felles vinkelreferanse.",
                    ),
                ],
            ))
        documentation_groups = [basis, ("Nettgrunnlag", (F("network_reference", "Dokument og revisjon"),), "")]
        if data.get("system", effective.get("system")) == "AC3":
            from upstream import motor_connection_text
            delta, star = data.get("network_motor_delta_v"), data.get("network_motor_star_v")
            try:
                connection = motor_connection_text(float(data.get("voltage", effective.get("voltage"))), float(delta), float(star))
            except (TypeError, ValueError):
                connection = ""
            documentation_groups.append(("Kontroll av motorkobling", (
                positive("network_motor_delta_v", "Motorens merkespenning Δ (V)"),
                positive("network_motor_star_v", "Motorens merkespenning Y (V)"),
            ), connection))
        tabs.append(("Dokumentasjon", [*documentation_groups, *documentation[1]]))
        return tabs
    fields = [course, phase]
    if kind in ("switch", "contactor", "bus_tie"):
        fields.insert(
            0,
            (
                "Bryterdata",
                (positive("rating", "Merkestrøm In (A)"), STATE, *FEEDTHROUGH),
                "",
            ),
        )
    if kind in ("junction", "junction_box"):
        fields.insert(
            0,
            (
                "Koblingsdata",
                (
                    F("terminals", "Rekkeklemmer og tilkoblinger"),
                    F("enclosure", "Kapslingsgrad (IP)"),
                    F("glands", "Nipler og innføringer"),
                    *FEEDTHROUGH,
                ),
                "",
            ),
        )
    return [("Apparat", fields), documentation]


def _number(value, unit=""):
    if isinstance(value, str):
        try:
            value = float(value.replace(",", "."))
        except ValueError:
            return tr("Uavklart")
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
    ):
        return format(value, ".6g").replace(".", ",") + (" " + unit if unit else "")
    return tr("Uavklart")


def installed_cable_summary(data, effective):
    """Read the frozen product against the active installation, including inherited ambient."""
    basis = data.get("cable_basis") or {}
    merged = dict(effective)
    merged.update({k: v for k, v in data.items() if v not in (None, "")})
    temp = merged.get("ambient_temp", basis.get("temperature"))
    issue, message = rating_issue(merged)

    def value(key):
        return data.get(key) if data.get(key) is not None else basis.get(key)

    rows = []
    if basis.get("name"):
        rows.append(("Kabeltype", basis["name"]))
    else:
        note = "Velg kabel… åpner kabeltabellen."
        if any(data.get(k) not in (None, "") for k in ("area", "iz", "rho")):
            note = "Manuelle kabeldata. Velg kabel… for å knytte til et produkt."
        rows.append(("Kabeltype", note))
    if value("area") is not None:
        rows.append(("Faseleder", _number(value("area"), "mm²")))
    if data.get("neutral_same") in (True, "true", "yes"):
        rows.append(("Nøytralleder", "Samme impedans som faseleder" + (" · kabeltabell" if data.get("neutral_auto") else "")))
    elif basis.get("neutral_model") == "separate" and data.get("neutral_area"):
        rows.append(("Nøytralleder", "Egne impedansdata · " + _number(data["neutral_area"], "mm²")))
    if basis.get("factor") is not None:
        rows.append(("Samlet korreksjonsfaktor", _number(basis["factor"], "")))
    if basis.get("cores"):
        rows.append(("Antall ledere", str(basis["cores"])))
    if basis.get("installation") or effective.get("installation"):
        rows.append(
            ("Forlegningsmåte", str(basis.get("installation") or effective["installation"]))
        )
    if basis.get("grouping"):
        rows.append(("Gruppering", str(basis["grouping"])))
    if temp is not None:
        rows.append(("Omgivelsestemperatur", _number(temp, "°C")))
    if basis or data.get("iz") is not None:
        label = "Korrigert Iz" if basis else "Manuelt oppgitt Iz"
        if basis and temp is not None:
            label += " ved aktuell temperatur"
        rows.append((label, "Uavklart" if issue else _number(data.get("iz"), "A")))
    if message:
        rows.append(("Temperaturgrunnlag", message))
    return rows


class _Page(ttk.Frame):
    """A two-column dialog page which stacks its groups on smaller screens."""

    def __init__(self, notebook):
        super().__init__(notebook)
        self.view = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        style_bg = ttk.Style(self).lookup("TFrame", "background")
        if style_bg:
            self.view.configure(background=style_bg)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.view.yview)
        self.view.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.view.pack(side="left", fill="both", expand=True)
        self.content = ttk.Frame(self.view, padding=(5, 5))
        self.window = self.view.create_window(0, 0, anchor="nw", window=self.content)
        self.blocks = []
        self.columns = 0
        self.viewport_width = 0
        self.minimum_pair_width = max(860, ui_font(self).measure("0" * 84))
        self.content.bind(
            "<Configure>",
            lambda _: self.view.configure(scrollregion=self.view.bbox("all")),
        )
        self.view.bind("<Configure>", self._size)

    def _size(self, event):
        if event.width == self.viewport_width:
            return
        self.viewport_width = event.width
        self.view.itemconfigure(self.window, width=max(1, event.width))
        count = 2 if event.width >= self.minimum_pair_width else 1
        if count != self.columns:
            self.columns = count
            self.content.columnconfigure(0, weight=1, uniform="panels")
            self.content.columnconfigure(
                1, weight=1 if count == 2 else 0, uniform="panels" if count == 2 else ""
            )
            self.reflow()

    def reflow(self):
        count = self.columns or 1
        visible = [b for b in self.blocks if not getattr(b, "context_hidden", False)
                   and not getattr(b, "method_hidden", False)]
        for idx, block in enumerate(visible):
            block.grid(row=idx // count, column=idx % count, sticky="new", padx=4, pady=3)

    def block(self, title):
        frame = ttk.LabelFrame(self.content, text=tr(title), padding=(9, 6))
        self.blocks.append(frame)
        frame.grid(row=len(self.blocks) - 1, column=0, sticky="new", padx=4, pady=3)
        frame.columnconfigure(1, weight=1)
        return frame

    def install_scroll(self):
        def move(event):
            if self.view.yview() != (0.0, 1.0):
                delta = (
                    (1 if event.num == 5 else -1)
                    if event.num in (4, 5)
                    else (-1 if event.delta > 0 else 1)
                )
                self.view.yview_scroll(3 * delta, "units")
                return "break"

        def attach(widget):
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, move, add=True)
            for child in widget.winfo_children():
                attach(child)

        attach(self.content)


class CircuitFields:
    """Typed tabs for one object. values() returns edits, with None for explicit clearing."""

    def __init__(self, parent, project, selection, *, results=None, cable_layout=None, on_product_change=None):
        self.product_settings = None
        self.parent = parent
        self.project = project
        self.selection = tuple(selection)
        scope, ident = selection
        self.obj = next(
            obj
            for obj in project["nodes" if scope == "node" else "edges"]
            if obj["id"] == ident
        )
        self.data = self.obj.get("data", {})
        self.kind = self.obj["kind"] if scope == "node" else "edge"
        self.effective = resolve_settings(project, scope, ident)
        self.input_context = inherited_context(self.effective, project, ident)
        self.fields = {}
        self.variables = {}
        self.widgets = {}
        self.original = {}
        self.pages = {}
        self.page_of = {}
        self.result_group = None
        self.is_upstream = self.kind == "source" or (
            self.kind == "board" and not any(e["target"] == ident for e in project["edges"])
        )
        self.fault_inputs = None
        self.confirm_shock = False
        self.cable_layout = cable_layout
        self.cable_topics = {}
        self.active_section = ""
        self.scope_choices = {}
        self.field_rows = {}
        self.context_blocks = {}
        self.inactive = set()
        self.network_caption = None
        self.inherit_enabled = self.data.get("inherit_settings", True)
        self.inherited_network = inherited_network(project, selection, self.obj, self.effective)
        shock_blocks = {}
        tabs = groups_for(project, scope, self.obj)
        if self.is_upstream:
            from upstream import FaultInputs, source_kind
            if self.kind == "board":
                # A root board is also a supply. Its ordinary network fields stay on the board page.
                source_groups = source_network_groups(self.data, self.effective, include_type=False)
                source_fields = {f.key: f for _, fields, _ in source_groups for f in fields}
                board_title, board_groups = tabs[0]
                tabs[0] = board_title, [
                    (name, tuple(source_fields.get(f.key, f) for f in fields), hint)
                    for name, fields, hint in board_groups
                ]
                primary = {f.key for _, fields, _ in board_groups for f in fields}
                source_groups = [(name, tuple(f for f in fields if f.key not in primary), hint)
                                 for name, fields, hint in source_groups]
                tabs.insert(1, ("Nettsystem", source_groups))
            slot = 1 if self.kind == "source" else 2
            if source_kind({**self.effective, **self.data}) == "dc":
                tabs.insert(slot, ("Kortslutningsdata", [("DC-kildemodell", DC_SOURCE,
                    "Oppgi dokumenterte verdier for hele forsyningen ved feil. En enkel resistiv modell "
                    "forutsetter at strømbegrensning og tidsforløp er vurdert.")]))
            else:
                tabs.insert(slot, ("Kortslutningsdata", []))
        if cable_layout is not None:
            self._cable_pages(cable_layout, tabs, shock_blocks)
            tabs = ()
        for title, groups in tabs:
            page = _Page(parent.page_parent() if hasattr(parent, "page_parent") else parent)
            page.help_text = tk.StringVar(page, tr("Røde felt mangler en gyldig verdi. Velg et felt og trykk F1 for hjelp."))
            help_line = ttk.Label(page, textvariable=page.help_text, foreground="#48626d",
                                  anchor="w", justify="left", padding=(8, 4), wraplength=620)
            help_line.pack(side="bottom", fill="x", before=page.view)
            page.bind("<Configure>", lambda e, w=help_line: w.configure(
                wraplength=max(180, e.width - 44)), add=True)
            self.pages[title] = page
            parent.add(page, text=title if hasattr(parent, "page_parent") else tr(title))
            if len(self.pages) == 1:
                if self.kind == "edge" and self.data.get("kind", "cable") == "cable":
                    self._add_installed_cable(page)
                if gear_type(self.kind, self.data) == "electronic_dc":
                    from vern_settings_ui import channel_readouts
                    details = channel_readouts(self.data, editable=on_product_change is not None)
                    if details:
                        block = page.block("Valgt elektronisk vern")
                        for row, (caption, value) in enumerate(details):
                            self._display_line(block, row, caption, value, result=True)
            for group_title, fields, hint in groups:
                block = page.block(group_title)
                if title == SHOCK_TAB and group_title in {info[0] for info in SHOCK_METHODS.values()}:
                    shock_blocks[group_title] = block
                controls = None
                if on_product_change and group_title == "Verninnstilling":
                    inputs = trip_inputs(self.data, self.effective.get("system"))
                    fields = (RATING, *inputs, *(f for f in fields if f != RATING and f not in TRIP_SETTING))
                    if not inputs:
                        from vern_settings_ui import TripSettings
                        controls = TripSettings
                elif on_product_change and group_title == "Utgangskanal" and self.data.get("dc_trip_points"):
                    from vern_settings_ui import ProductSettings
                    controls = ProductSettings
                self._fill_group(page, block, fields, hint, title, group_title)
                if controls:
                    self.product_settings = controls(block, self.data, on_product_change, on_help=page.help_text.set)
                    for form in (block, self.product_settings.inputs):
                        form.columnconfigure(0, minsize=field_label_width(form, "") + 10)
                    self.product_settings.grid(row=len(fields), column=0, columnspan=2, sticky="ew", pady=(2, 0))
                if title == "Fordeling":
                    if group_title == "Data for fordelingen":
                        self.result_group = page.block("Belastning i valgt driftsbilde")
                    elif group_title == "Nettdata":
                        standard = self.effective.get("standard")
                        if isinstance(standard, (tuple, list)):
                            standard = ", ".join(standard)
                        self._display_line(block, len(fields), "Gjeldende normgrunnlag", standard or tr("Uavklart"))
                        self.supply_group = page.block("Innmating og feilstrøm")
                        self.refresh_results(results or [])
            if len(self.pages) == 1 and self.kind not in ("source", "board"):
                if self.kind in ("ups", "transformer", "vfd", "inverter", "load", "lamp", "motor", "socket"):
                    self.result_group = page.block("Beregnede verdier i valgt driftsbilde")
                    self.refresh_results(results or [])
                self._add_context(page)
            if self.is_upstream and title == "Kortslutningsdata" and not groups:
                self.fault_inputs = FaultInputs(page, self.data, self.effective)
            if self.is_upstream and title == ("Mating" if self.kind == "source" else "Nettsystem"):
                self._source_voltages(page)
            page.install_scroll()
        if shock_blocks:
            method_var = self.variables["shock_method"]
            def show_shock_evidence(*_):
                for title, block in shock_blocks.items():
                    block.method_hidden = tr(title) != method_var.get()
                    if block.method_hidden:
                        block.grid_remove()
                    elif not getattr(block, "context_hidden", False):
                        block.grid()
                page = self.page_of["shock_method"]
                if hasattr(page, "reflow"):
                    page.reflow()
            method_var.trace_add("write", show_shock_evidence)
            show_shock_evidence()
        if "cable_factor_ref" in self.widgets:
            proof = self.widgets["cable_factor_ref"]
            row = int(proof.grid_info()["row"])
            controls = proof.master.grid_slaves(row=row)
            def show_factor_reference(*_):
                needed = (self.variables["cable_factor"].get().strip()
                          or self.fields["installation"].read(self.variables["installation"].get()) == CUSTOM
                          or self.variables["cable_factor_ref"].get().strip())
                for widget in controls:
                    widget.grid() if needed else widget.grid_remove()
            for key in ("cable_factor", "installation"):
                self.variables[key].trace_add("write", show_factor_reference)
            show_factor_reference()
        self.input_rows = {key: (field, self.variables[key], self.widgets[key]) for key, field in self.fields.items()}
        for key, variable in self.variables.items():
            variable.trace_add("write", self._refresh_context if key in CONTEXT_CHOICES else self._refresh_missing)
        self._refresh_context()
        if self.kind in ("board", "load", "lamp", "motor", "socket"):
            self.variables["system"].trace_add("write", lambda *_: self.refresh_results([]))
        if self.network_caption is not None:
            for key in ("system", "voltage", "frequency", "earthing"):
                if key in self.variables:
                    self.variables[key].trace_add("write", self._refresh_network_caption)
            self._refresh_network_caption()
        if "dc_set_voltage" in self.widgets and "voltage" in self.variables:
            self.variables["voltage"].trace_add("write", lambda *_: self.widgets["dc_set_voltage"].refresh_guidance())
        rated_fields = [key for key in self._nameplate_keys if key in self.widgets]
        if len(rated_fields) >= 3:
            def refresh_proposals(*_):
                for key in rated_fields:
                    self.widgets[key].refresh_guidance()
            for key in rated_fields:
                self.variables[key].trace_add("write", refresh_proposals)

    def _refresh_missing(self, *_):
        show_required(self.input_rows, self.kind, self.data, self.input_context, self.inactive)

    def _refresh_context(self, *_):
        if "inherit_settings" in self.variables:
            inherit = self.variables["inherit_settings"].get() == "on"
            if inherit != self.inherit_enabled:
                self.inherit_enabled = inherit
                self.inherited_network = inherited_network(self.project, self.selection, self.obj, self.effective, inherit=inherit)
                if self.network_caption is not None:
                    self._refresh_network_caption()
        inactive = inactive_fields(self.fields, lambda k: self.variables[k].get(),
                                   self.kind, self.inherited_network, self.data)
        changed = self.inactive ^ inactive
        self.inactive = inactive
        refresh_inheritance(self.project, self.obj, self.input_rows, self.inherited_network, self.input_context)
        self._refresh_missing()
        for key in changed:
            for widget in self.field_rows.get(key, ()):
                widget.grid_remove() if key in inactive else widget.grid()
        touched = set()
        for block, (page, keys) in self.context_blocks.items():
            hide = keys <= inactive
            if hide == getattr(block, "context_hidden", False):
                continue
            block.context_hidden = hide
            if hide:
                block.grid_remove()
            elif not getattr(block, "method_hidden", False):
                block.grid()
            touched.add(page)
        for page in touched:
            if hasattr(page, "reflow"):
                page.reflow()

    def _fill_group(self, page, block, fields, hint, title, group_title):
        if fields:
            self.context_blocks[block] = page, {field.key for field in fields}
        for row, field in enumerate(fields):
            self._add_field(page, block, row, field)
        if hint:
            self._note(block, len(fields), hint)
        if fields == I2_RULES:
            ttk.Button(block, text=tr("Bruk generelt IEC-krav (1,45 × Iz)"),
                       command=lambda: fill_iec_overload(self.variables)).grid(
                           row=len(fields) + 1, column=0, columnspan=2, sticky="w", pady=4)
        if title == SHOCK_TAB and group_title == SHOCK_METHODS["ads"][0]:
            ttk.Button(block, text=tr("Bekreft studie for aktiv matevei"),
                       command=self._confirm_shock_study).grid(
                           row=len(fields) + 1, column=0, columnspan=2, sticky="w", pady=4)

    def _cable_pages(self, layout, tabs, shock_blocks):
        self.pages["Kabel"] = layout.main_page
        page = ScrollableForm(self.parent, horizontal=False)
        page.view = page.canvas
        page.help_text = tk.StringVar(page)
        self.pages["Avansert"] = page
        self.parent.add(page, text=tr("Avansert"))
        self.sections = {}
        self.advanced_block("Manuelle kabeldata")
        by_topic = dict(tabs)
        for group_title, fields, _ in by_topic.pop("Kabel"):
            for field in fields:
                if field.key in CABLE_PRIMARY_KEYS:
                    layout.add_field(self, field)
            remaining = tuple(f for f in fields if f.key not in CABLE_PRIMARY_KEYS)
            if remaining:
                by_topic.setdefault("Dokumentasjon", []).append((group_title, remaining, ""))
        by_topic["Dokumentasjon"].extend((
            ("Utstyr og kildedata", APPARATUS, ""),
            ("Sertifikat og Ex-merking", META[3:6], ""),
            ("Jordingsfunksjoner", EARTH, ""),
            ("Lokale nettverdier", (SYSTEM, VOLTAGE, FREQ, EARTHING),
             "Tomme nettverdier følger prosjektet og kursens matevei."),
        ))
        for topic, groups in by_topic.items():
            body = self.advanced_block(topic)
            for title, fields, hint in groups:
                block = self._advanced_group(body, title)
                for field in fields:
                    self.cable_topics[field.key] = topic
                self._fill_group(page, block, fields, hint, topic, title)
                if topic == SHOCK_TAB and title in {v[0] for v in SHOCK_METHODS.values()}:
                    shock_blocks[title] = block
        self._cable_rules(page)
        help_line = ttk.Label(page, textvariable=page.help_text, anchor="w", foreground="#48626d",
                              wraplength=450, justify="left", padding=(7, 4))
        help_line.grid(row=2, column=0, sticky="ew")
        page.bind("<Configure>", lambda e: help_line.configure(wraplength=max(160, e.width-36)), add=True)
        page.bind_fields()

    @staticmethod
    def _advanced_group(body, title):
        grid = body.field_groups
        block = ttk.LabelFrame(grid, text=tr(title), padding=(8, 5))
        block.grid(row=grid.grid_size()[1], column=0, sticky="ew", padx=2, pady=3)
        block.columnconfigure(1, weight=1)
        return block

    def advanced_block(self, title):
        """Return the section's content area; callers may pack additional controls here."""
        if title not in self.sections:
            page = self.pages["Avansert"]
            outer = ttk.Frame(page.content)
            outer.pack(fill="x", padx=6, pady=(3, 0))
            button = ttk.Button(outer, text="▸  " + tr(title),
                                command=lambda: self.open_section("" if self.active_section == title else title))
            button.cable_navigation = True
            button.pack(fill="x")
            interior = ttk.Frame(outer, padding=(8, 0))
            grid = ttk.Frame(interior)
            grid.columnconfigure(0, weight=1)
            grid.pack(fill="x")
            interior.field_groups = grid
            self.sections[title] = button, interior
        return self.sections[title][1]

    def open_section(self, title):
        if title and title not in self.sections:
            return False
        page = self.pages["Avansert"]
        self.parent.select(page)
        if self.active_section:
            button, interior = self.sections[self.active_section]
            button.configure(text="▸  " + tr(self.active_section))
            interior.pack_forget()
        self.active_section = title
        if title:
            button, interior = self.sections[title]
            button.configure(text="▾  " + tr(title))
            interior.pack(fill="x")
            page.bind_fields()
            page.update_idletasks()
            y = button.winfo_rooty() - page.content.winfo_rooty()
            page.canvas.yview_moveto(y / max(1, page.content.winfo_height()))
        return True

    def _cable_rules(self, page):
        topic = "Kontrollvalg og referanser"
        parent = self.advanced_block(topic)
        scope = self._advanced_group(parent, "Arv og virkeområde")
        self._flag(scope, 0, "inherit_settings", "Arv fra prosjekt og matevei", asserted=False,
                   topic=topic)
        ttk.Label(scope, text=tr("Begrens disse lokale verdiene til denne forbindelsen")).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=4)
        for index, field in enumerate(BASIS):
            value = tk.BooleanVar(scope, value=field.key in self.data.get("local_only_settings", []))
            self.scope_choices[field.key] = value
            ttk.Checkbutton(scope, text=tr(field.label), variable=value).grid(
                row=2 + index // 2, column=index % 2, sticky="w", pady=1)
        keys = (*OBJECT_CHECKS["edge"], *("earth_" + role for role in ("pe", "is", "ie", "fe")))
        for key in keys:
            title = CRITERIA[key]
            block = self._advanced_group(parent, title)
            self.context_blocks[block] = page, {"skip_" + key}
            self._flag(block, 0, "skip_" + key, "Utfør kontroll", asserted=True, topic=topic)
            for row, field in enumerate((F(key + "_standard", "Standard for kontrollen"),
                                         F(key + "_ref", "Kravgrunnlag · utgave og punkt")), 1):
                if field.key not in self.fields:
                    self.cable_topics[field.key] = topic
                    self._add_field(page, block, row, field)

    def _flag(self, group, row, key, label, *, asserted, topic):
        # Stored flags are sparse. Checking the default restores ordinary inheritance/checks.
        field = _DefaultOnFlag(key, label, asserted=asserted)
        display = field.display(self.data.get(key))
        var = tk.StringVar(group, value=display)
        widget = ttk.Checkbutton(group, text=tr(label), variable=var, onvalue="on", offvalue="off")
        widget.grid(row=row, column=0, columnspan=2, sticky="w")
        self.fields[key], self.variables[key], self.widgets[key] = field, var, widget
        self.field_rows[key] = (widget,)
        self.original[key] = display
        self.page_of[key] = self.pages["Avansert"]
        self.cable_topics[key] = topic

    def _source_voltages(self, page):
        from upstream import network_expectations
        try:
            expected = network_expectations({**self.effective, **self.data})
        except (TypeError, ValueError):
            return
        values = [(caption, expected[key]) for key, caption in (
            ("ll", "Linjespenning U L–L"), ("ln", "Fasespenning U L–N"),
            ("phase_earth", "Nominell spenning fase–jord ved kilden"),
        ) if expected[key] is not None]
        if values:
            group = page.block("Spenninger ved tilkoblingspunktet")
            for row, (caption, value) in enumerate(values):
                self._display_line(group, row, caption, _number(value, "V"))

    @staticmethod
    def _note(group, row, text):
        # The note contributes to this grid column's requested width. Wrapping
        # from the group allocation feeds that width back into Tk on Windows.
        note = ttk.Label(group, text=tr(text), wraplength=360, justify="left")
        note.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(5, 2))
        return note

    def _add_installed_cable(self, page):
        group = page.block("Valgt kabel og installasjon")
        display = self.data
        network = cable_network(self.project, self.obj)
        product = rating_product(self.data, network.get("installation"))
        if product and rating_context(network, self.data) != self.data.get("cable_context"):
            try:
                display = select_installed_cable(self.data, product, network)
            except (TypeError, ValueError):
                display = dict(self.data, iz=None)
        rows = installed_cable_summary(display, self.effective)
        for row, (title, value) in enumerate(rows):
            if title == "Nøytralleder" and display.get("neutral_same") in (True, "yes", "true"):
                check = ttk.Checkbutton(group, text=value)
                check.state(["selected", "disabled"])
                ttk.Label(group, text=tr(title)).grid(row=row, column=0, sticky="w")
                check.grid(row=row, column=1, sticky="w")
            else:
                self._display_line(group, row, title, value)

    def _add_context(self, page):
        group = page.block("Tilkobling og gjeldende nett")
        scope, ident = self.selection
        nodes = {n["id"]: n for n in self.project["nodes"]}

        def label(ident):
            obj = nodes.get(ident, {})
            tag = obj.get("data", {}).get("tag", "")
            name = obj.get("name") or ident
            return f"{tag} · {name}" if tag and tag != name else name

        if scope == "edge":
            captions = [
                ("Fra", label(self.obj["source"])),
                ("Til", label(self.obj["target"])),
            ]
        else:
            feed = [e for e in self.project["edges"] if e["target"] == ident]
            names = [label(e["source"]) for e in feed]
            captions = [
                (
                    "Tegnet innmating",
                    ", ".join(names) or tr("Ingen innkommende forbindelse"),
                )
            ]
        for i, (title, value) in enumerate(captions):
            self._display_line(group, i, title, value)
        title = "Gjeldende inngangsnett" if self.kind in ("ups", "vfd", "transformer", "inverter") else "Gjeldende nett"
        self.network_caption = tk.StringVar(group)
        cell = self._display_line(group, len(captions), title, "")
        cell.configure(textvariable=self.network_caption)

    def selected_system(self):
        return self._network_value("system")

    def _network_value(self, key):
        if key not in self.variables:
            return self.effective.get(key)
        try:
            value = self.fields[key].read(self.variables[key].get())
        except ValueError:
            return None
        if value is not None:
            return value
        if key != "system":
            upstream, local = self.inherited_network.get("system"), self.selected_system()
            if upstream and local and (upstream == "DC") != (local == "DC"):
                return None
        return self.inherited_network.get(key)

    def _refresh_network_caption(self, *_):
        system = self.selected_system()
        voltage = self._network_value("voltage")
        hz = self._network_value("frequency")
        parts = [v for v in (tr(dict(SYSTEM.choices).get(system, "")), _number(voltage, "V") if voltage else "",
                             _number(hz, "Hz") if hz and system != "DC" else "", self._network_value("earthing")) if v]
        self.network_caption.set(" · ".join(parts) or tr("Uavklart"))

    @staticmethod
    def _display_line(group, row, title, value, *, result=False):
        title = tr(title)
        ttk.Label(group, text=title, wraplength=field_label_width(group, title), justify="left").grid(
            row=row, column=0, sticky="nw", pady=2, padx=(0, 12)
        )
        options = {"background": "#e5eff4", "foreground": "#173b4c", "padding": (6, 1)} if result else {}
        val = ttk.Label(group, text=value, wraplength=265, justify="left", **options)
        val.grid(row=row, column=1, sticky="ew" if result else "nw", pady=2)
        return val

    def _add_field(self, page, group, row, field):
        field = switch_state_field(field, self.kind, self.data)
        key = field.key
        if key in self.fields:
            raise ValueError(f"Dobbelt felt {key}")
        caption = tr(field.label)
        label = ttk.Label(group, text=caption, wraplength=field_label_width(group, caption), justify="left")
        label.grid(row=row, column=0, sticky="w", pady=3, padx=(0, 8))
        current = cable_field_initial(key, self.data) if self.cable_layout else self.data.get(key)
        if key == "source_type" and not current:
            from upstream import source_kind
            current = source_kind({**self.effective, **self.data})
        options = reference_options(key, self.project, self.obj, current)
        field = field.for_display(options)
        if field.choices and isinstance(current, (dict, list)):
            display = str(current)
        else:
            display = field.display(current)
        var = tk.StringVar(group, value=display)
        options = [name for _, name in field.choices] if field.choices else None
        if options is not None and current not in (None, "") and not display:
            display = str(current)
            var.set(display)
            options.insert(0, display)
        entry = guided_input(
            group, var, key, label=caption, choices=options, numeric=field.numeric,
            suggestions=SUGGESTIONS.get(key, ()),
            data=self._live_nameplate if key in (*self._nameplate_keys, *self._document_keys, "output_frequency", "dc_set_voltage") else self.data,
            effective=self.input_context, kind=self.kind, on_help=page.help_text.set,
        )
        entry.grid(row=row, column=1, sticky="ew", pady=3)
        self.field_rows[key] = label, entry
        self.fields[key] = field
        self.variables[key] = var
        self.widgets[key] = entry
        self.original[key] = display
        self.page_of[key] = page

    _nameplate_keys = ("rated_kva", "generator_kw", "generator_pf", "transformer_uk_pct",
                       "transformer_ur_pct", "transformer_ux_pct")

    _document_keys = ("equipment_ref", "input_ref", "output_ref", "ups_bypass_ref", "ups_charger_ref",
                      "transformer_ref", "generator_ref")

    def _live_nameplate(self):
        values = dict(self.data)
        for key in (*self._nameplate_keys, *self._document_keys, "frequency", "voltage"):
            if key in self.variables:
                values[key] = self.variables[key].get()
        return values

    def focus_field(self, key):
        if key not in self.widgets or key in self.inactive:
            return False
        widget = self.widgets[key]
        page = self.page_of[key]
        if key in self.cable_topics:
            self.open_section(self.cable_topics[key])
        else:
            self.parent.select(page)
        self.parent.update_idletasks()
        height = page.content.winfo_height()
        if height:
            y = (widget.winfo_rooty() - page.content.winfo_rooty()) / height
            page.view.yview_moveto(max(0, y - 0.1))
        widget.focus_set()
        return True

    def refresh_results(self, results):
        if self.result_group is None:
            return
        rows = [r for r in results if (r.get("scope"), r.get("id")) == self.selection]
        if any(
            r.get("key") == "topology" and r.get("status") == "pending" for r in rows
        ):
            rows = []
        if self.kind == "board":
            summary = board_summary(rows, {"system": self.selected_system()})
            supply = board_supply(self.project, self.obj["id"], results)
            for child in self.supply_group.winfo_children():
                child.destroy()
            for row, (title, value) in enumerate(supply):
                self._display_line(self.supply_group, row, title, value, result=True)
        elif self.kind in ("load", "lamp", "motor", "socket"):
            load = next((r for r in rows if r["key"] == "load" and r.get("status") != "skipped"), {})
            summary = [("Belastningsstrøm Ib", _number(load.get("current_a"), "A"))]
            if self.selected_system() in ("AC1", "AC3"):
                summary.append(("Tilsynelatende effekt S", _number(load.get("apparent_kva"), "kVA")))
        else:
            p = next(
                (
                    r
                    for r in rows
                    if r["key"] == "conversion" and r.get("status") == "calculated"
                ),
                {},
            )
            load = next(
                (
                    r
                    for r in rows
                    if r["key"] == "load"
                    and r.get("status") not in ("skipped", "pending")
                ),
                {},
            )
            summary = [
                ("Dimensjonerende inngangseffekt", _number(p.get("actual"), "kW")),
                (
                    "Inngangsstrøm ved nominell spenning",
                    _number(load.get("current_a"), "A"),
                ),
            ]
        for child in self.result_group.winfo_children():
            child.destroy()
        for row, (title, value) in enumerate(summary):
            self._display_line(self.result_group, row, title, value, result=self.kind == "board")

    def _confirm_shock_study(self):
        self.confirm_shock = True
        self.page_of["shock_method"].help_text.set(
            tr("Studien knyttes til gjeldende matevei og verninnstillinger når du bruker utkastet eller beregner med F5.")
        )

    def values_with_norms(self, norm_patch, *, focus_error=True):
        patch = self.values(focus_error=focus_error)
        if "local_only_settings" in patch and "local_only_settings" in norm_patch:
            from standard_basis import PROFILE_KEYS
            other = [k for k in patch["local_only_settings"] or () if k not in PROFILE_KEYS]
            profile = [k for k in norm_patch["local_only_settings"] or () if k in PROFILE_KEYS]
            norm_patch = dict(norm_patch, local_only_settings=other + profile or None)
        return {**patch, **norm_patch}

    def values(self, *, focus_error=True):
        patch = {}
        for key, var in self.variables.items():
            if key in self.inactive:
                continue
            if self.cable_layout and not self.cable_layout.route_active(key):
                continue
            raw = var.get()
            if raw == self.original[key]:
                continue
            field = self.fields[key]
            try:
                value = field.read(raw)
            except ValueError as exc:
                if focus_error:
                    self.focus_field(key)
                raise ValueError(f"{tr(field.label)}: {exc}") from None
            if value != self.data.get(key):
                patch[key] = value
        if self.scope_choices:
            old = self.data.get("local_only_settings", [])
            if any(var.get() != (key in old) for key, var in self.scope_choices.items()):
                selected = [key for key in old if key not in self.scope_choices]
                selected.extend(key for key, var in self.scope_choices.items() if var.get())
                patch["local_only_settings"] = selected or None
        if self.is_upstream:
            from upstream import edit_network_fields
            updated = self.data
            if self.fault_inputs:
                try:
                    updated = self.fault_inputs.apply(updated)
                except ValueError:
                    self.parent.select(self.pages["Kortslutningsdata"])
                    raise
            updated = edit_network_fields(updated, patch, is_source=self.kind == "source", effective=self.effective)
            return {k: updated.get(k) for k in set(self.data) | set(updated)
                    if self.data.get(k) != updated.get(k)}
        return patch
