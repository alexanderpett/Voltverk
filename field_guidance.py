"""Guidance for native input fields. Display text is separate from project data."""

from dataclasses import dataclass
from math import hypot, isfinite, sqrt
import tkinter as tk
from tkinter import ttk

from localization import tr
from overload import IEC_OVERLOAD_RULE


@dataclass(frozen=True)
class Advice:
    prompt: str
    help: str
    suggestions: tuple[str, ...] = ()
    inherited: bool = False


def fill_iec_overload(variables):
    """Apply the explicitly selected general overload criterion to the current draft."""
    variables["i2_factor"].set("1,45")
    variables["i2_rule_ref"].set(IEC_OVERLOAD_RULE)


def _group(keys, prompt, help_, suggestions=()):
    return dict.fromkeys(keys.split(), Advice(prompt, help_, tuple(suggestions)))


# Listed values are editable choices, never default values for a calculation.
SECTIONS = ("1,5", "2,5", "4", "6", "10", "16", "25", "35", "50", "70", "95", "120", "150", "185", "240")
VOLTAGES = ("24", "48", "110", "230", "400", "440", "480", "690")
STANDARD_SUGGESTIONS = ("NEK 400:2026", "NEK 400:2022", "IEC 61892", "IEC 60364", "IEC 60079-14")
GUIDANCE = {}
for rows in (
    _group("_name name", "Navn i tegningen", "Skriv et gjenkjennelig navn, for eksempel «Nødlys i verksted»."),
    _group("tag", "Fra tagliste", "Bruk utstyrsbetegnelsen fra taglisten eller enlinjeskjemaet. Feltet er valgfritt."),
    _group("description", "Funksjon og plassering", "Beskriv hva utstyret forsyner, eller hvor det er plassert."),
    _group("course_no", "Fra kursfortegnelsen", "Bruk kursnummeret i fordelingens kursfortegnelse."),
    _group("terminal_ref terminals glands", "Fra koblingsskjema", "Bruk klemmebetegnelse eller angitt utførelse i utstyrets koblingsskjema."),
    _group("manufacturer", "Fabrikat på merkeskilt", "Bruk produsentnavnet på merkeskiltet eller velg en profil fra utstyrsbiblioteket."),
    _group("model order_code", "Fra merkeskilt eller katalog", "Skriv produsentens eksakte type- eller bestillingsbetegnelse for installert utstyr."),
    _group("certificate", "Fra sertifikatet", "Skriv sertifikatnummeret med revisjon og eventuelt suffiks X eller U slik det står i sertifikatet."),
    _group("ex_type ex_marking", "Fra Ex-merkingen", "Bruk beskyttelsesart eller fullstendig Ex-merking fra merkeskiltet. Kontroller mot sertifikatet."),
    _group("board_type", "Velg eller skriv tavletype", "Velg fordelingens funksjon i anlegget eller skriv en egen betegnelse.",
           ("Hovedfordeling", "Underfordeling", "Nødstrømsfordeling", "UPS-fordeling", "Motorfordeling")),
    _group("enclosure", "IP-grad fra merkeskilt", "Oppgi kapslingsgraden som er dokumentert for den monterte utførelsen."),
    _group("enclosure_material busbar_material", "Materiale fra datablad", "Hent materialet for den aktuelle delen fra tavlebyggerens dokumentasjon."),
    _group("source_type", "Velg type mating", "Velg nett med oppgitte verdier, en generator eller en likestrømskilde. Symbolet og de tilgjengelige kildefeltene følger valget."),
    _group("network_profile", "Velg nettsystem", "Velg en dokumentert kombinasjon av nominell spenning, fordelingssystem og lederføring. Egendefinert gir tilgang til enkeltverdiene."),
    _group("fault_c", "Fra kortslutningsrapporten", "Velg spenningsfaktoren som ble brukt i rapporten for dette feiltilfellet. Samme strøm gir ulik utledet impedans ved ulik spenningsfaktor.", ("0,95", "1", "1,05", "1,1")),
    _group("fault_pf", "Fra kortslutningsrapporten", "Angi effektfaktoren ved kortslutning for den aktuelle feiltypen og driftstilstanden."),
    _group("source_reference", "Rapport og driftstilstand", "Oppgi rapportnummer, side og driftssituasjon for disse kortslutningsverdiene."),
    _group("network_vector_group", "Fra transformatorens merkeskilt", "Velg eller skriv dokumentert koblingsgruppe og klokketall.", ("Dyn11","Dyn5","Yyn0","Dd0")),
    _group("system output_system bound_system", "Velg strømsystem", "Velg vekselstrøm med angitt faseantall eller likestrøm for dette tilkoblingspunktet."),
    _group("earthing output_earthing", "Velg fordelingssystem", "Velg eller skriv fordelingssystemet som er dokumentert for installasjonen.",
           ("IT", "TN-S", "TN-C", "TN-C-S", "TT")),
    _group("standard", "Velg eller skriv standard", "Oppgi aktuelle standarder, deler og utgaver fra prosjektets normgrunnlag. Et valg i listen kan utvides med delnummer og utgave.", STANDARD_SUGGESTIONS),
    _group("voltage output_voltage ups_bypass_voltage", "Velg eller skriv volt", "Bruk nominell spenning ved det aktuelle tilkoblingspunktet. For trefase oppgis spenningen mellom to faseledere.", VOLTAGES),
    _group("frequency output_frequency ups_bypass_frequency", "Velg eller skriv Hz", "Bruk nominell frekvens på den aktuelle siden av utstyret. Frekvens gjelder vekselstrøm.", ("50", "60")),
    _group("phase", "Velg tilkoblede ledere", "Velg faselederne som er tilkoblet ifølge koblingsskjemaet. L1–N, L2–N og L3–N forutsetter fremført nøytralleder."),
    _group("ln_voltage output_ln_voltage", "Fra dokumenterte nettdata", "Oppgi dokumentert spenning mellom faseleder og nøytralleder på denne siden av utstyret."),
    _group("installation", "Fra forlegningsgrunnlag", "Velg forlegningsmåten som gjelder denne kabelen. Kursdata bruker kabeltabellen for den valgte forlegningen."),
    _group("cable_grouping", "Fra kabeltabell", "Velg antall kretser og gruppering som svarer til den faktiske forlegningen."),
    _group("cable_factor", "Automatisk fra tabell", "La feltet stå tomt for tabellens samlede faktor. En egen dokumentert faktor erstatter tabellens faktor."),
    _group("cable_factor_ref", "Ved egen faktor", "Oppgi dokument, revisjon og avsnitt som hjemler egen samlet korreksjonsfaktor."),

    _group("ambient_temp temperature", "Temperatur ved kabelen", "Angi dimensjonerende omgivelsestemperatur langs kabelen, også når produsentens belastningstabell mangler denne temperaturen.", ("25", "30", "35", "40", "45", "50", "55", "60", "65", "70", "75", "80", "85", "90")),
    _group("area neutral_area pe_area ext_area", "Velg eller skriv mm²", "Bruk lederens nominelle tverrsnitt fra kabelmerkingen eller produktbladet. Angi aktuell fase-, N- eller PE-leder.", SECTIONS),
    _group("length", "Lengde langs traseen", "Angi faktisk kabellengde én vei langs traseen i meter. Returveien inngår i beregningsmetoden."),
    _group("ext_length", "Lengde én vei i meter", "Skriv lengden av skjøteledningen som skal kontrolleres, målt én vei."),
    _group("ext_cores", "Antall ledere", "Bruk lederantallet på skjøteledningens merking.", ("2", "3", "4", "5")),
    _group("drive_rated_a", "Fra omformerens merkeskilt", "Bruk merkestrømmen som er oppgitt for omformerens utgang ved aktuelle driftsbetingelser."),
    _group("board_temperature_c", "Temperatur inne i tavlen", "Angi forventet temperatur inne i fordelingen ved drift. Verdien gjelder fordelingen. Kabelens omgivelsestemperatur angis langs kabeltraseen."),
    _group("board_operator", "Velg betjening", "Angi hvem fordelingen er beregnet for, i samsvar med prosjektets eller tavlebyggerens dokumentasjon."),
    _group("capacity", "Fra tavlens merkeskilt", "Bruk merkestrømmen som tavlebyggeren oppgir for fordelingen og den aktuelle utførelsen."),
    _group("existing_a", "Fra lastliste eller måling", "Oppgi eksisterende belastningsstrøm utenom tegnede laster. Skriv 0 når alle belastningene allerede er modellert."),
    _group("kw", "Fra lastliste · W eller kW", "Bruk aktiv elektrisk inngangseffekt ved aktuelt driftspunkt. Skriv f.eks. 18 W eller 0,018 kW. Tall uten enhet tolkes som kW."),
    _group("input_kw feedthrough_kw", "Fra lastliste eller datablad", "Bruk aktiv elektrisk inngangseffekt i kW ved aktuelt driftspunkt. Ved kjent wattverdi deler du på 1000."),
    _group("pf input_pf ext_pf feedthrough_pf generator_pf", "cos φ fra lastdata", "Bruk dokumentert effektfaktor for last og driftspunkt. Skriv et desimaltall over 0 til og med 1."),
    _group("efficiency", "η fra virkningsgradskurven", "Oppgi virkningsgraden ved aktuell last som andel. For eksempel registreres 96 % som 0,96."),
    _group("design_demand_factor", "Fra dokumentert lastliste", "Angi samtidighetsfaktoren fra lastlisten som andel over 0 til og med 1."),
    _group("i2_factor", "Velg krav eller angi faktor", "Grensen i ampere er faktoren multiplisert med kabelens korrigerte Iz. Velg IEC-knappen for det generelle kravet, eller angi prosjektets verdi og kravreferanse."),
    _group("i2_rule_ref", "Dokument, utgave og punkt", "Angi kravet til forholdet mellom vernets konvensjonelle utløsestrøm og kabelens strømføringsevne i denne kursen."),
    _group("i2_setting_a", "Fra utløserens datablad", "Angi Ir som den dokumenterte I₂-verdien gjelder ved. Kontrollen bruker den aktuelle innstillingen."),
    _group("i2_time_s", "Fra produsentens prøvedata", "Konvensjonell prøvetid for oppgitt I₂ i sekunder. Se prøvetiden i verndokumentasjonen."),
    _group("rating ir_a magnetic_setting_a i2_a", "Fra verndata", "Bruk vernets merkedata eller faktiske utløserinnstilling. «Velg vern…» henter apparatdata fra produktbiblioteket."),
    _group("iz neutral_iz", "Fra korrigert kabelgrunnlag", "Bruk strømføringsevnen etter korreksjon for den aktuelle lederens forlegning, omgivelsestemperatur og gruppering."),
    _group("rho neutral_rho ext_rho dc_rho_max", "Fra kabelens lederdata", "Oppgi resistivitet for angitt materiale og temperatur i Ω·mm²/m. Kabelvelgeren kan hente dokumenterte lederdata."),
    _group("x_ohm_km neutral_x_ohm_km ext_x_ohm_km ac_r_hot ac_r_cold mesh_op_r_km", "Fra kabelens impedansdata", "Hent lederens impedanskomponent fra kabeldata ved angitt temperatur og frekvens. Skriv i Ω/km."),
    _group("loop_r_cold loop_r_hot loop_x ext_fault_r_km ext_fault_x_km", "Impedans for hel feilsløyfe", "Bruk resistans eller reaktans for hele feilsløyfen, inkludert returleder, ved oppgitt temperatur i Ω/km."),
    _group("ac_r_min ac_r_max ac_x_min ac_x_max", "Fra kortslutningsrapport", "Bruk kildeimpedans per fase i ohm for angitt feiltilfelle. På fanen «Kortslutningsdata» kan også feilstrøm og cos φ registreres."),
    _group("ac_cmin ac_cmax", "c fra feilberegningen", "Bruk spenningsfaktoren som hører til dette tilfellet i kortslutningsberegningen."),
    _group("dc_set_voltage", "Følger Un", "Oppgi innstilt spenning mellom L+ og L−. Tomt felt følger Un. Laststrøm og prosentvis spenningsfall beregnes ved Un."),
    _group("dc_psu_count", "Én PSU", "Antall strømforsyninger koblet til samme DC-skinne. Registrer samlet kapasitet og kortslutningsdata.", ("1", "2", "3", "4")),
    _group("dc_bank_current_a", "Fra strømforsyningens data", "Dokumentert tilgjengelig kontinuerlig strøm etter reduksjon for temperatur, lastdeling og eventuell reserve."),
    _group("dc_bank_ref", "Datablad eller beregning", "Oppgi dokument og side for tilgjengelig strøm ved innstilt spenning. Dokumenter lastdelingen ved parallellkobling."),
    _group("dc_mid_conductor", "Velg midtleder", "M er en separat midtleder. PEM kombinerer beskyttelsesleder (PE) og midtleder (M). Registrer om lederen er fremført."),
    _group("dc_umin dc_rmax", "Fra DC-kildens data", "Bruk dokumentert minimumsspenning eller maksimal indre resistans fra DC-kildens modell for feiltilfellet."),
    _group("ac_breaking_ka", "Fra vernets datablad", "Bruk dokumentert bryteevne i kA for apparatets aktuelle spenning, strømtype og driftsbetingelser."),
    _group("dc_trip_max_a", "Øvre grense i DC-verndokumentet", "Bruk bare et sammenhengende område med samme dokumenterte maksimale brytetid. La feltet stå tomt når dokumentasjonen kun viser ett prøvepunkt."),
    _group("dc_trip_voltage", "Spenningsgrunnlag for DC-vernet", "Oppgi DC-kretsspenningen produsenten eller en dokumentert prøve bruker for punktet med garantert total brytetid."),
    _group("dc_connection_ref", "Kilde for DC-polkobling", "Oppgi dokument og side som bekrefter serieforbundne poler, bryteretning, polaritet og tillatt L/R for denne koblingen."),
    _group("dc_return_path", "Velg dokumentert retur", "Bekreft lik leder bare når materiale, tverrsnitt og lengde stemmer for tur og retur."),
    _group("endpoint_time_limit", "Fra kravgrunnlaget for kortslutning", "Oppgi største tillatte brytetid for feil mellom strømførende ledere ved kabelenden, i sekunder. Kontroller at kravet gjelder aktuelt spenningssystem og driftsbilde."),
    _group("endpoint_time_ref", "Dokument, utgave og punkt", "Oppgi prosjektkrav eller standardpunkt som fastsetter tidsgrensen ved kortslutning. En jordfeilgrense er et eget krav."),
    _group("endpoint_time_override", "Valgfritt prosjektkrav", "Oppgi avvikende tidsgrense i sekunder sammen med en dokumentert begrunnelse."),
    _group("endpoint_time_reason", "Begrunnelse og dokument", "Beskriv hva som begrunner prosjektets avvikende kortslutningsgrense."),
    _group("adiabatic_k", "Fra kabelens temperaturgrunnlag", "Oppgi k i A√s/mm² for ledermaterialet, isolasjonen og start- og sluttemperaturene som gjelder ved feilen."),
    _group("drop_limit time_limit ext_drop_limit ext_fault_time_limit", "Fra prosjektets kravgrunnlag", "Oppgi grensen som gjelder denne kursen, fra angitt standardpunkt eller prosjektkrav. Registrer tilhørende kravreferanse."),
    _group("time_override drop_override", "Prosjektets lokale grense", "Angi avvikende prosjektgrense for denne kursen og fyll inn begrunnelsen. Sammenlign også med referansekravet."),
    _group("time_reason drop_reason", "Begrunnelse og referanse", "Oppgi årsak, kravstiller og dokumentreferanse for den lokale grensen."),
    _group("time bound_t_s trip_s ext_fault_trip_s ex_trip_s", "Total brytetid fra vernkurve", "Bruk dokumentert øvre totale brytetid ved aktuell feilstrøm, driftsinnstilling og feiltype."),
    _group("bound_i_min bound_i_max bound_setting_a bound_hz bound_voltage bound_conditions", "Fra vernets tidsgrunnlag", "Bruk området og vilkårene som hører til produsentens dokumenterte totale brytetid for dette vernet."),
    _group("time_fault_a", "Fra feilberegningen", "Angi feilstrømmen ved vernet for feiltypen og driftsscenarioet som tidskontrollen gjelder."),
    _group("trip_a ext_fault_trip_a", "Fra vernets utløsekurve", "Angi strømterskelen som vernet er garantert å løse ut ved på de dokumenterte betingelsene."),
    _group("ex_te_s ex_ia_in", "Fra motorens Ex-sertifikat", "Bruk tE eller forholdet IA/In oppgitt for denne motoren i sertifikatet eller på merkeskiltet."),
    _group("start_current_a start_duration_s", "Fra motorens startdata", "Bruk målt eller dokumentert startforløp for motoren med valgt startmetode og mekanisk last."),
    _group("start_trace", "Tid og strøm fra startforløp", "Skriv punkter som «0,05; 150 | 0,4; 90» med tid i sekunder og strøm i ampere. Tallene viser formatet."),
    _group("ex_trip_ia_in", "Fra vernvurderingen", "Oppgi IA/In som ble brukt til å bestemme brytetiden til motorvernet."),
    _group("ext_current", "Fra forventet belastning", "Oppgi dimensjonerende strøm gjennom skjøteledningen for lasten som skal tilkobles."),
    _group("adiabatic_k pe_k", "Fra leder- og isolasjonsdata", "Bruk k-verdien for ledermateriale, isolasjon og de aktuelle start- og sluttemperaturene."),
    _group("let_through_i2t pe_i2t", "Fra vernets I²t-kurve", "Oppgi dokumentert øvre total gjennomsluppet energi for installert vern, innstilling og hele feilstrømområdet ved aktuell spenning."),
    _group("dc_i2t_ik_max_a dc_i2t_ik_ref", "Fra DC-feilstrømsstudien", "Bruk prospektiv maksimal pol–pol-strøm ved starten av kabelen, med aktuell driftstilstand, spenning og kildeimpedans."),
    _group("let_through_i2t_ref pe_i2t_ref", "Fra energi- eller prøvedokumentasjonen", "Oppgi dokument, revisjon og tabell eller figur som gir øvre total I²t for dette vernet. Bekreft gyldighetsområdet i Kursdata."),
    _group("earth_roles", "Velg eller skriv funksjoner", "Oppgi dokumenterte jordingsfunksjoner. Flere kan skilles med komma i samsvar med anleggets jordingsfilosofi.", ("PE", "IE", "IS", "FE", "PE, IE", "PE, IS")),
    _group("mesh_op_r mesh_op_x mesh_op_e mesh_op_angle", "Fra stasjonær kildemodell", "Hent verdien fra dokumentert stasjonær modell ved tomgang. Spenning og fasevinkel må ha felles referanse for samkjørte kilder."),
    _group("rated_kva generator_kw generator_xdpp", "Fra maskinens merkedata", "Bruk ytelsen eller reaktansen på produsentens merkegrunnlag for det aktuelle utstyret."),
    _group("transformer_group", "Fra transformatorens skilt", "Velg eller skriv hele koblingsgruppen fra merkeskiltet, inkludert klokketall.", ("Dyn11", "Dyn5", "Yyn0", "Dd0")),
    _group("transformer_uk_pct transformer_ur_pct transformer_ux_pct", "Fra kortslutningsprøven", "Hent uk, ur og ux fra samme kortslutningsprøve, i prosent på samme spennings- og effektbasis."),
    _group("ups_static_switch", "Betegnelse i UPS-skjema", "Oppgi tag eller type på den statiske omløpsbryteren i produsentens UPS-skjema."),
    _group("ups_bypass_mode", "Velg bypassstilling", "Bruk bypassstillingen i aktuell driftsbeskrivelse. Tegn de tilhørende matingene i enlinjeskjemaet."),
    _group("ups_runtime_min ups_mode_ref ups_dc_voltage", "Fra batteriets datablad", "Bruk UPS-leverandørens batteri- eller autonomidata ved angitt belastning og driftsforhold."),
    _group("ups_short_current_a ups_short_duration_s ups_long_current_a ups_long_duration_s", "Fra vekselretterens feilkurve", "Hent strøm og tilhørende varighet for samme feiltype og driftsmodus fra UPS-leverandørens kurve."),
    _group("ups_static_i2t ups_static_withstand_a ups_static_withstand_s ups_static_rated_a ups_transfer_ms", "Fra omløpsbryterens datablad", "Hent verdi og tilhørende varighet eller betingelser fra databladet for den statiske bryteren."),
    _group("ups_overload_pct ups_overload_duration_s ups_rated_kw", "Fra UPS-leverandøren", "Bruk UPS-ens merkeverdi eller sammenhørende verdier fra overlastkurven for valgt driftsmodus."),
    _group("design_basis", "Dokument og revisjon", "Henvis til prosjektets dimensjoneringsgrunnlag med dokumentnummer, revisjon og relevant avsnitt."),
):
    GUIDANCE.update(rows)


def _num(data, key, *, zero=False):
    try:
        number = float(str(data.get(key)).replace(",", "."))
        return number if isfinite(number) and (number >= 0 if zero else number > 0) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _derived(key, data, kind):
    if kind == "source" and data.get("source_type") == "generator":
        kva, kw, pf = (_num(data, k) for k in ("rated_kva", "generator_kw", "generator_pf"))
        if pf and pf <= 1 and kva and key == "generator_kw":
            return kva * pf, "Sn × cos φ", "kW"
        if pf and pf <= 1 and kw and key == "rated_kva":
            return kw / pf, "Pn / cos φ", "kVA"
        if key == "generator_pf" and kw and kva and kw <= kva:
            return kw / kva, "Pn / Sn", ""
    if kind == "transformer":
        uk = _num(data, "transformer_uk_pct")
        ur = _num(data, "transformer_ur_pct", zero=True)
        ux = _num(data, "transformer_ux_pct", zero=True)
        if key == "transformer_uk_pct" and None not in (ur, ux) and (ur or ux):
            return hypot(ur, ux), "√(ur² + ux²)", "%"
        if key == "transformer_ux_pct" and uk and ur is not None and uk >= ur:
            ratio = ur / uk
            return uk * sqrt((1 - ratio) * (1 + ratio)), "√(uk² − ur²)", "%"
        if key == "transformer_ur_pct" and uk and ux is not None and uk >= ux:
            ratio = ux / uk
            return uk * sqrt((1 - ratio) * (1 + ratio)), "√(uk² − ux²)", "%"
    return None


def format_value(value):
    if isinstance(value, float):
        return f"{value:.9g}".replace(".", ",")
    if isinstance(value, (tuple, list)):
        return ", ".join(map(str, value))
    return str(value)


def number_from_data(data, effective, key):
    for source in (data, effective):
        try:
            value = float(str(source.get(key, "")).replace(",", "."))
        except (TypeError, ValueError):
            continue
        if value > 0 and isfinite(value):
            return value
    return None


def advice_for(key, *, label="", choices=None, numeric=False, kind="", data=None,
               effective=None, project=None, suggestions=(), hint=None, prompt=None):
    data = data or {}
    item = GUIDANCE.get(key)
    if item is None:
        if key.endswith("_standard"):
            item = GUIDANCE["standard"]
        elif key.endswith("_ref") or key == "ref":
            item = Advice("Dokument, revisjon og side", "Oppgi dokumentnummer eller tittel, revisjon og siden eller punktet hvor verdien eller kravet står.")
        elif choices:
            item = Advice("Velg i listen", tr("Velg alternativet for «{label}» som gjelder i denne kursen.", label=label))
        elif numeric:
            item = Advice("Verdi fra datablad", tr("Hent «{label}» fra utstyrets datablad eller dokumentert beregning. Bruk enheten i feltetiketten.", label=label))
        else:
            item = Advice("Fra prosjektdokumentasjon", tr("Registrer «{label}» fra tegning, utstyrsdokumentasjon eller prosjektets kravgrunnlag.", label=label))
    if key == "existing_a":
        item = Advice(item.prompt, item.help + " Velg 0 A dersom all eksisterende last er tegnet.", ("0",))
    elif key == "rated_kva" and not data.get("generator_kw") and not data.get("generator_pf"):
        item = Advice("Merkeytelse fra merkeskilt", "Velg eller oppgi apparatets dokumenterte merkeytelse i kVA.",
                      ("5", "10", "15", "20", "25", "30", "40", "50", "63", "80", "100", "125", "160", "250", "400", "630", "1000"))
    elif key == "ambient_temp":
        item = Advice(item.prompt, item.help, ("-20", "0", "20", "25", "30", "35", "40", "45", "50", "55", "60", "70", "80", "90"))
    elif key == "rating" and data.get("device_class") == "Elektronisk vern DC":
        item = Advice("Fra valgt utgangskanal", "Bruk «Velg vern…» for å hente dokumenterte kanalinnstillinger. "
                      "Ved manuell registrering oppgir du strømmen for én kanal.")
        suggestions = ("0,5", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "12")
    elif key == "rating" and kind == "socket":
        item = Advice("Merkestrøm fra stikkontakten",
                      "Velg eller skriv stikkontaktens merkestrøm fra merkingen. "
                      "Belastningen som skal beregnes, registreres med egne lastdata.",
                      ("6", "10", "16", "20", "32", "63", "125"))
    elif key == "rating" and kind and kind not in ("breaker", "motor_protection"):
        item = Advice("Fra apparatets merkeskilt", "Oppgi apparatets merkestrøm fra merkeskilt eller datablad for installert modell.")
    short, detail = prompt or tr(item.prompt), hint or tr(item.help)
    options = tuple(map(str, suggestions or item.suggestions))
    eff = effective or {}
    origin = eff.get("_sources", {}).get(key)
    inherited = bool(origin) and eff.get(key) not in (None, "")
    if inherited:
        raw = eff[key]
        value = format_value(raw)
        shown = {"AC3": "AC · trefase", "AC1": "AC · enfase", "DC": "DC · likestrøm"}.get(value, value) if key == "system" else value
        unit = {"voltage": " V", "frequency": " Hz", "ambient_temp": " °C", "drop_limit": " %", "time_limit": " s", "endpoint_time_limit": " s"}.get(key, "")
        if key == "system":
            shown = tr(shown)
        short = tr("Arvet · {value}", value=shown + unit)
        detail = tr("Arvet fra {origin} · {value}. {detail}", origin=origin, value=shown + unit, detail=detail)
        if not choices:
            options = (value, *options)
    elif key == "output_frequency" and kind == "transformer" and (in_hz := number_from_data(data, eff, "frequency")):
        value = format_value(in_hz)
        short = tr("Fra primærsiden · {value} Hz", value=value)
        detail = tr("En transformator endrer ikke frekvensen. Beregningen bruker {value} Hz fra primærsiden.", value=value)
        options = (value, *options)
    elif key == "dc_set_voltage" and (nominal := number_from_data(data, eff, "voltage")):
        value = format_value(nominal)
        short = tr("Følger Un · {value} V", value=value)
        options = (value,)
    elif key in ("earthing", "output_earthing") and not choices and (
            data.get("output_system") if key == "output_earthing" else data.get("system") or eff.get("system")) == "DC":
        from dc_supply import DC_SCHEMES
        options = DC_SCHEMES
    elif key == "dc_rho_max" and eff.get("system") == "DC":
        product = data.get("cable_product") or data.get("cable_basis") or {}
        area = number_from_data(product, {}, "area")
        r90 = number_from_data(product, {}, "r90")
        if r90 and area and product.get("reference") and isfinite(r90 * area):
            value = format_value(r90 * area / 1000)
            short = tr("Forslag fra R90 i kabeltabellen")
            detail = (f"Ved 90 °C gir R90 × A / 1000 = {value} Ω·mm²/m. "
                      f"Velg bare hvis 90 °C er dokumentert øvre ledertemperatur for det modellerte feiltilfellet. {product['reference']}")
            options = (value, *options)
    elif computed := _derived(key, data, kind):
        number, formula, unit = computed
        if isfinite(number):
            value = format_value(number)
            short = tr("Forslag · {value} {unit}", value=value, unit=unit).rstrip()
            detail = tr("Beregnet forslag · {formula} = {value} {unit}. Velg verdien i listen for å bruke den. {detail}", formula=formula, value=value, unit=unit, detail=detail)
            options = (value, *options)
    documents = ("equipment_ref", "input_ref", "output_ref", "ups_bypass_ref", "ups_charger_ref",
                 "transformer_ref", "generator_ref")
    if key in documents:
        entered = [data[name].strip() for name in documents if name != key
                   and isinstance(data.get(name), str) and data[name].strip()]
        if entered:
            options = (*entered, *options)
            short = tr("Velg dokument eller skriv referanse")
            detail += " Listen inneholder dokumenter registrert på apparatet. Velg bare en referanse som dekker denne verdien."
    return Advice(short, detail, tuple(dict.fromkeys(options)), inherited=inherited)


def inherited_context(effective, project, own_id):
    """Present readable origins for actual inherited values, omitting local overrides."""
    names = {obj["id"]: str(obj["data"].get("tag") or obj.get("name") or obj["id"])
             for collection in ("nodes", "edges") for obj in project.get(collection, ())}
    sources = {}
    for key, source in effective.get("_sources", {}).items():
        if source == own_id:
            continue
        component, suffix, output = source.partition(" · ")
        if component.startswith("Gren "):
            ident = component[5:]
            title = "gren " + names.get(ident, ident)
        else:
            title = names.get(component, component)
        sources[key] = title + suffix + output
    return {**effective, "_sources": sources}


def reference_options(key, project, obj, current):
    """Store stable object IDs while presenting names and tags to the operator."""
    if key in ("ex_protection_id", "ext_fault_protection_id", "time_device_id", "bound_device_id", "shock_ads_device_id"):
        kinds = {"breaker", "motor_protection"}
        if key == "shock_ads_device_id":
            kinds.add("rcd")
        nodes = [n for n in project.get("nodes", ()) if n["kind"] in kinds]
        if key == "bound_device_id":
            nodes = [n for n in nodes if n["id"] == obj["id"]]
        options = [(n["id"], f"{n['data'].get('tag') or n['name'] or n['id']} · {n['id']}") for n in nodes]
    elif key == "shock_ads_source_id":
        kinds = {"source", "board", "transformer", "ups", "vfd", "inverter"}
        options = [(n["id"], f"{n['data'].get('tag') or n['name'] or n['id']} · {n['id']}")
                   for n in project.get("nodes", ()) if n["kind"] in kinds]
    elif key in ("time_case", "start_case", "shock_ads_case"):
        cases = project.get("settings", {}).get("scenarios", {})
        options = [(name, name) for name in dict.fromkeys(("Normal", *cases))]
        if key == "start_case":
            options.append(("*", "Alle dokumenterte driftsscenarioer (*)"))
    else:
        return None
    if current and all(i != current for i, _ in options):
        options.append((current, f"{current} · mangler i prosjektet"))
    return (("", "Ikke angitt"), *options)


def guided_input(parent, variable, key, *, label="", choices=None, suggestions=(), hint=None,
                 prompt=None, numeric=False, data=None, effective=None, project=None,
                 kind="", width=17, on_help=None, hover_enabled=None, name=None):
    """Create a normal ttk input. Hints never enter its StringVar, undo history or export."""
    def advice():
        values = data() if callable(data) else data
        return advice_for(key, label=label or key, choices=choices, suggestions=suggestions,
                          hint=hint, prompt=prompt, numeric=numeric, data=values,
                          effective=effective, project=project, kind=kind)

    initial = advice()
    dynamic = key in ("dc_set_voltage", "rated_kva", "generator_pf", "generator_kw", "transformer_uk_pct",
                      "transformer_ur_pct", "transformer_ux_pct")
    args = dict(textvariable=variable, width=width)
    if name:
        args["name"] = name
    if choices is not None:
        widget = ttk.Combobox(parent, values=tuple(choices), state="readonly", **args)
    elif initial.suggestions or dynamic or key in ("input_ref", "output_ref", "equipment_ref", "ups_charger_ref", "ups_bypass_ref", "transformer_ref", "generator_ref"):
        widget = ttk.Combobox(parent, values=initial.suggestions, **args)

        def before_list():
            refresh_prompt()
            widget.configure(values=advice().suggestions)
        widget.configure(postcommand=before_list)
    else:
        widget = ttk.Entry(parent, **args)

    background = ttk.Style(widget).lookup("TEntry", "fieldbackground") or "white"
    ghost = tk.Label(widget, fg="#506873", bg=background, anchor="w", bd=0,
                     padx=0, pady=0, takefocus=False)
    widget.field_advice = advice
    widget.prompt_widget = ghost
    focused = False
    tip = None
    timer = None
    neutral = choices[0] if choices and choices[0] in (
        "", tr("Uspesifisert"), tr("Ikke angitt"), tr("Arv fra matevei"), tr("Arv fra forsyning"),
    ) else None

    full_prompt = ""
    last_render = None

    def fit_prompt(event=None):
        nonlocal last_render
        width = event.width if event else ghost.winfo_width()
        if (full_prompt, width) == last_render:
            return
        last_render = (full_prompt, width)
        text = full_prompt
        font_name = ghost.cget("font")

        def measure(value):
            return int(ghost.tk.call("font", "measure", font_name, "-displayof", ghost, value))

        if width > 1 and measure(text) > width:
            lo, hi = 0, len(text)
            while lo < hi:
                end = (lo + hi + 1) // 2
                if measure(text[:end].rstrip() + "…") <= width:
                    lo = end
                else:
                    hi = end - 1
            text = text[:lo].rstrip() + "…" if measure("…") <= width else ""
        ghost.configure(text=text)

    ghost.bind("<Configure>", fit_prompt)

    def refresh_prompt(*_):
        nonlocal full_prompt
        if focused:
            ghost.place_forget()
            return
        value = variable.get()
        if value and value != neutral:
            ghost.place_forget()
            return
        note = advice()
        if value and not note.inherited:
            ghost.place_forget()
            return
        full_prompt = note.prompt
        fit_prompt()
        reserve = 27 if isinstance(widget, ttk.Combobox) else 9
        ghost.place(x=5, rely=.5, relwidth=1, width=-reserve, anchor="w")

    widget.refresh_guidance = refresh_prompt

    def hide_tip(*_):
        nonlocal tip, timer
        if timer is not None:
            widget.after_cancel(timer)
            timer = None
        if tip is not None:
            tip.destroy()
            tip = None

    def show_tip():
        nonlocal tip, timer
        hide_tip()
        if not widget.winfo_ismapped():
            return
        note = advice()
        detail = note.help
        if on_help:
            on_help(detail)
        tip = tk.Toplevel(widget)
        tip.withdraw()
        tip.wm_overrideredirect(True)
        ttk.Label(tip, text=f"{note.prompt}\n{detail}", padding=(8, 6), wraplength=320, relief="solid",
                  borderwidth=1, justify="left").pack()
        tip.update_idletasks()
        x = max(0, min(widget.winfo_rootx(), widget.winfo_screenwidth() - tip.winfo_reqwidth()))
        y = widget.winfo_rooty() + widget.winfo_height() + 3
        if y + tip.winfo_reqheight() > widget.winfo_screenheight():
            y = max(0, widget.winfo_rooty() - tip.winfo_reqheight() - 3)
        tip.wm_geometry(f"+{x}+{y}")
        tip.deiconify()
        timer = widget.after(10000, hide_tip)

    def schedule_tip(_event=None):
        nonlocal timer
        hide_tip()
        enabled = hover_enabled() if callable(hover_enabled) else hover_enabled
        if enabled is None:
            enabled = widget.option_get("fieldHelp", "Voltverk").lower() not in ("false", "0", "off")
        if enabled:
            timer = widget.after(700, show_tip)

    def on_focus(_event):
        nonlocal focused
        focused = True
        refresh_prompt()
        if on_help:
            on_help(advice().help)
        elif not variable.get():
            schedule_tip()

    def on_blur(_event):
        nonlocal focused
        focused = False
        hide_tip()
        refresh_prompt()

    def click_prompt(event):
        widget.focus_set()
        # Keep readonly combobox behaviour on a click in its text portion.
        if choices is not None and not widget.instate(("disabled",)):
            widget.event_generate("<ButtonPress-1>", x=event.x + 5, y=widget.winfo_height() // 2)
            widget.event_generate("<ButtonRelease-1>", x=event.x + 5, y=widget.winfo_height() // 2)
        return "break"

    def explicit_help(_event):
        show_tip()
        return "break"

    def dispose(event):
        if event.widget == widget:
            hide_tip()
            variable.trace_remove("write", trace)

    ghost.bind("<Button-1>", click_prompt)
    for target in (widget, ghost):
        target.bind("<Enter>", schedule_tip, add=True)
        target.bind("<Leave>", hide_tip, add=True)
    widget.bind("<FocusIn>", on_focus, add=True)
    widget.bind("<FocusOut>", on_blur, add=True)
    widget.bind("<KeyPress>", hide_tip, add=True)
    def dismiss_help(_event):
        if tip is not None:
            hide_tip()
            return "break"

    widget.bind("<F1>", explicit_help, add=True)
    widget.bind("<Escape>", dismiss_help, add=True)
    widget.bind("<ButtonPress-1>", hide_tip, add=True)
    trace = variable.trace_add("write", refresh_prompt)
    widget.bind("<Destroy>", dispose, add=True)
    refresh_prompt()
    return widget
