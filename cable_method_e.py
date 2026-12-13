"""Tabulated ampacity for LV multicore EPR copper power cables in free air."""
from bisect import bisect_left
from functools import lru_cache

from cable_catalog import ambient_value, conductor_limit, standard_rows

REFERENCE = "NEK 400:2022, tillegg 52B, tabell 52B-12, 52B-14 og 52B-20"
LADDER = "Stiger, knekter mm."
PERFORATED = "Perforert kabelbro"
SOLID = "Uperforert kabelbro"
TOUCHING = "Uten avstand"
SPACED = "Minst én kabeldiameter"
CLEARANCE = "Tabellavstand bekreftet"

# Thermal current at 30 °C in air, 90 °C conductor, two / three loaded cores.
BASE = {
    1.5: (26, 23), 2.5: (36, 32), 4: (49, 42), 6: (63, 54),
    10: (86, 75), 16: (115, 100), 25: (149, 127), 35: (185, 158),
    50: (225, 192), 70: (289, 246), 95: (352, 298), 120: (410, 346),
    150: (473, 399), 185: (542, 456), 240: (641, 538), 300: (741, 621),
}
TEMPERATURES = tuple(range(10, 81, 5))
TEMPERATURE_FACTORS = (1.15, 1.12, 1.08, 1.04, 1, .96, .91, .87, .82, .76, .71, .65, .58, .50, .41)

# 52B-20, one layer on horizontal supports. Rows correspond to 1/2/3/6
# supports (touching) or 1/2/3 (spaced). Columns: 1/2/3/4/6[/9] cables.
GROUP_FACTORS = {
    (LADDER, TOUCHING): (
        (1, .87, .82, .80, .79, .78), (1, .86, .80, .78, .76, .73),
        (1, .85, .79, .76, .73, .70), (1, .84, .77, .73, .68, .64)),
    (PERFORATED, TOUCHING): (
        (1, .88, .82, .79, .76, .73), (1, .87, .80, .77, .73, .68),
        (1, .86, .79, .76, .71, .66), (1, .84, .77, .73, .68, .64)),
    (SOLID, TOUCHING): (
        (.97, .84, .78, .75, .71, .68), (.97, .83, .76, .72, .68, .63),
        (.97, .82, .75, .71, .66, .61), (.97, .81, .73, .69, .63, .58)),
    (LADDER, SPACED): (
        (1, 1, 1, 1, 1), (1, .99, .98, .97, .96), (1, .98, .97, .96, .93)),
    (PERFORATED, SPACED): (
        (1, 1, .98, .95, .91), (1, .99, .96, .92, .87), (1, .98, .95, .91, .85)),
}


@lru_cache(maxsize=1)
def _products():
    return {(row["name"], row["reference"]): row for row in standard_rows()
            if row.get("family") in ("BFOU", "RFOU") and row.get("usage") == "power"
            and row.get("voltage") == "0,6/1 kV" and row.get("equal_working_cores", 0) >= 2}


def _count(value, label):
    try:
        n = float(value)
        if n.is_integer() and n >= 1:
            return int(n)
    except (TypeError, ValueError, OverflowError):
        pass
    raise ValueError(f"Oppgi {label} som et positivt heltall.")


def _group(route):
    n = _count(route.get("cable_e_circuits"), "antall kurser per bro eller stige")
    trays = _count(route.get("cable_e_trays"), "antall broer eller stiger")
    support = route.get("cable_e_support")
    spacing = route.get("cable_e_spacing")
    if support not in (LADDER, PERFORATED, SOLID) or spacing not in (TOUCHING, SPACED):
        raise ValueError("Velg underlag og angi om kablene berører hverandre eller har minst én kabeldiameters avstand.")
    if trays > 1 and route.get("cable_e_clearance") != CLEARANCE:
        raise ValueError("Bekreft tabellavstanden mellom bro og vegg og mellom eventuelle broer.")
    matrix = GROUP_FACTORS.get((support, spacing), ())
    r = bisect_left((1, 2, 3, 6), trays)
    c = bisect_left((1, 2, 3, 4, 6, 9), n)
    if r >= len(matrix) or c >= len(matrix[r]):
        raise ValueError("Tabell 52B-20 mangler faktor for denne avstanden og dette antallet kabler eller broer.")
    return matrix[r][c]


def rated_row(raw, route, network, phase, ambient, hz):
    from phase_loads import ALL, LINE_PAIRS, PHASES

    product = _products().get((raw.get("name"), raw.get("reference")))
    if (not product or raw.get("usage") != "power" or conductor_limit(raw) != 90
            or raw.get("manufacturer", "Draka") != "Draka"
            or any(raw.get(k) != product.get(k) for k in ("family", "cores", "voltage", "area", "material"))
            or raw.get("equal_working_cores", product["equal_working_cores"]) != product["equal_working_cores"]
            or raw.get("area") not in BASE):
        raise ValueError("Metode E mangler dokumentert Cu/EPR-flerlederkabel for dette produktet og tverrsnittet.")
    if hz not in (50, 60) or network.get("system") not in ("AC1", "AC3"):
        raise ValueError("Metode E-tabellen i Voltverk gjelder vekselstrøm ved 50 eller 60 Hz.")
    try:
        voltage = float(str(network.get("voltage")).replace(",", "."))
    except (TypeError, ValueError):
        voltage = None
    if voltage is None or not 0 < voltage <= 1000:
        raise ValueError("Metode E for denne kabelen krever kjent nominell AC-spenning på høyst 1 kV.")
    if phase in ("LL", "LN", *LINE_PAIRS, *PHASES) or network["system"] == "AC1":
        loaded = 2
    elif phase in (None, "", ALL):
        loaded = 3
    else:
        raise ValueError("Fasekoblingen angir ikke antallet belastede ledere.")
    cores = product["equal_working_cores"]
    if cores < loaded or loaded == 3 and cores >= 4 and network.get("network_neutral") != "none":
        raise ValueError("Bekreft antall belastede ledere og eventuell strøm i nøytrallederen for den valgte kabelen.")
    if ambient is None:
        raise ValueError("Angi omgivelsestemperaturen ved kabelen.")
    ambient = ambient_value(ambient)
    if not TEMPERATURES[0] <= ambient <= TEMPERATURES[-1]:
        raise ValueError("Temperaturtabellen for metode E dekker 10–80 °C omgivelsestemperatur.")
    t = bisect_left(TEMPERATURES, ambient)
    k_temp = TEMPERATURE_FACTORS[t]
    k_group = _group(route)
    base = BASE[raw["area"]][loaded - 2]
    conditions = (f"Metode E, ett lag like belastede kabler, {loaded} belastede ledere. "
                  f"Tabellstrøm {base:g} A ved 30 °C. Temperaturfaktor {k_temp:g} ved "
                  f"{TEMPERATURES[t]} °C. Gruppefaktor {k_group:g} etter tabell 52B-20. Minst 20 mm til vegg.")
    return dict(raw, ampacity=base, factor=k_temp * k_group, installation="E", temperature=ambient,
                frequency=f"{hz} Hz", conditions=conditions, ampacity_table_ref=REFERENCE)
