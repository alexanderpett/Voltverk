"""24 V DC electronic load protection. One preset represents one output channel.

An electronic shutdown indication, a typical switch-off time, and an upstream
protective device's guaranteed total clearing time have distinct meanings.
Keep these display-only samples out of the trip_s and curve_points APIs.
"""

from dataclasses import dataclass
from math import isfinite

from mcb_characteristic import MCBTest


ABBTB = "https://library.e.abb.com/public/2ff88bf66ae66ce3c125784500273cee/2CDC444002D0201.pdf"
ABB4 = "https://library.e.abb.com/public/0f60694c843848e383a5c844cdfa6043/9AKK108467A7088_Rev_B.pdf"
ABB_CP = "https://library.e.abb.com/public/cde4a94bcbbc413485443385f409f11c/2CDC114102L0201.pdf"
PHOENIX = "https://www.phoenixcontact.com/en-us/products/device-circuit-breakers-"
DC_CLASS = "Elektronisk vern DC"

# ETIM 10 and article-level GTIN are from the linked product pages. The
# configurable CBMC ... NO-C does not publish one universal GTIN.
_GTIN = {
    "2CDE601101R2905": "4016779829960", "2CDE601101R2001": "4016779829984",
    "2CDE601101R2002": "4016779830003", "2CDE601101R2003": "4016779830027",
    "2CDE601101R2004": "4016779830041", "2CDE601101R2006": "4016779830065",
    "2CDE601101R2008": "4016779830089", "2CDE601101R2010": "4016779830102",
    "2CDE601101R2012": "4016779830126", "2CDE601102R0110": "4053546053135",
    "2CDE601102R0512": "4053546053159", "2905743": "4046356992350",
    "2905744": "4046356992367", "2906031": "4055626149349",
    "2906032": "4055626149356", "2910411": "4055626448572",
}


def _fmt(number):
    return f"{number:g}".replace(".", ",")


def _point(rating, label, factor, lower_s, upper_s, outcome, condition, *, above=False):
    # x is a threshold or a current-limiting level, not a measured fault current.
    point = dict(label=label, current_a=round(rating * factor, 9),
                 upper_s=upper_s, outcome=outcome, condition=condition)
    if lower_s is not None:
        point["lower_s"] = lower_s
    if above:
        point["above_threshold"] = True
    return point


@dataclass(frozen=True)
class _Device:
    manufacturer: str
    sku: str
    model: str
    url: str
    channels: int
    settings: tuple
    voltage: tuple
    module_max_a: float

    def channel(self, amps, source, conditions, points, **fields):
        if self.sku in _GTIN:
            fields["gtin"] = _GTIN[self.sku]
        suffix = f" · kanal {_fmt(amps)} A" if self.channels > 1 else ""
        key = self.manufacturer.split()[0].lower() + "-" + self.sku
        if self.channels > 1:
            key += f"-{amps:g}A".replace(".", "_")
        description = (f"{self.channels} kanaler. Valgt kanal {_fmt(amps)} A. " if self.channels > 1
                       else "Én kanal med fast merkestrøm. ")
        description += (f"24 V DC ({_fmt(self.voltage[0])}–{_fmt(self.voltage[1])} V). "
                        f"Maks. {_fmt(self.module_max_a)} A per enhet før eventuell reduksjon. "
                        "Kontroller forsyning, temperatur og samlet last. "
                        "Tidene gjelder elektronisk utkobling. Total brytetid må dokumenteres separat.")
        return dict(
            id=key, name=self.model + suffix, kind="breaker",
            data=dict(
                manufacturer=self.manufacturer, model=self.model, order_code=self.sku,
                etim_class="EC003538", etim_release="10.0",
                equipment_ref=self.url, device_class=DC_CLASS, operating_system="DC",
                product_standard="UL 2367", trip_class="Elektronisk", rating=amps,
                poles=1, curve_setting_a=amps, dc_nominal_v=24, dc_channels=self.channels,
                dc_module_max_a=self.module_max_a, dc_settings_a=list(self.settings),
                dc_voltage_range_v=list(self.voltage), dc_trip_points=points,
                curve_ref=source, curve_conditions=conditions, description=description, **fields,
            ),
        )


# ABB CP-C.1 24/5.0, /10.0 and /20.0, 2CDC114102L0201 p. 3. Each circuit
# was at rated load before the short. No fault-current value was published,
# so these measurements are contextual notes and never plotted as trip points.
_CP_TESTS_S = {
    0.5: (2.55, 2.44, 2.527), 1: (1.82, 2.07, 2.58),
    2: (0.5446, 0.603, 0.71395), 4: (0.2308, 0.271, 0.27651),
    6: (None, 0.104, 0.12746), 8: (None, 0.203, 0.23448),
    10: (None, None, 0.18421), 12: (None, None, 0.18208),
}


def _single_channel():
    for amps in (0.5, 1, 2, 3, 4, 6, 8, 10, 12):
        sku = "2CDE601101R" + ("2905" if amps == 0.5 else f"20{amps:02d}")
        name = f"EPD24-TB-101-{amps:g}A"
        url = f"https://new.abb.com/products/{sku}/" + name.lower().replace(".", "-")
        dev = _Device("ABB", sku, name, url, 1, (amps,), (18, 32), amps)
        limit = 1.8 if amps <= 6 else 1.5 if amps <= 10 else 1.3
        overload = f"Typisk 3 s fra 1,1 til {_fmt(limit)} × In. Utløseterskel 1,05–1,35 × In."
        short = f"Ved strømbegrensning typisk {_fmt(limit)} × In. Utkobling avhenger av overstrømmen."
        conditions = (f"24 V DC, 25 °C. {overload} {short} Typisk 0,1–3 s. "
                      "Ved tett montering uten konveksjon angir ABB maks. 80 % kontinuerlig last.")
        source = "ABB 2CDC444002D0201, s. 2 og 4. " + ABBTB + "#page=4"
        if amps in _CP_TESTS_S:
            tests = ", ".join(f"{cp} A → {_fmt(t)} s" for cp, t in
                              zip((5, 10, 20), _CP_TESTS_S[amps]) if t is not None)
            conditions += f" Målt med ABB CP-C.1 24 V ved kortslutning etter merkelast ({tests})."
            source += "\nABB CP-C.1, 2CDC114102L0201, s. 3. " + ABB_CP + "#page=3"
        points = [
            _point(amps, "OL", 1.1, 3, 3, "Typisk overlasttid", overload),
            _point(amps, "LIM", limit, 0.1, 3, "Typisk ved strømbegrensning", short),
        ]
        yield dev.channel(amps, source, conditions, points, dc_limit_factor=limit)


def _abb_four_channel():
    # Technical data on p. 11 and the full selector tables on pp. 14–15 both
    # include 6 A, which is absent from the shorter web-store attribute list.
    for entry in (True, False):
        if entry:
            sku, name = "2CDE601102R0110", "EPD24-E4 1-10"
            settings, voltage, total, page = tuple(range(1, 11)), (18, 30), 40, 14
        else:
            sku, name = "2CDE601102R0512", "EPD24-A4 0.5-12"
            settings, voltage, total, page = (0.5, 1, 2, 3, 4, 5, 6, 8, 10, 12), (18, 32), 48, 15
        url = f"https://new.abb.com/products/{sku}/" + name.lower().replace(".", "-").replace(" ", "-")
        dev = _Device("ABB", sku, name, url, 4, settings, voltage, total)
        source = f"ABB 9AKK108467A7088 rev. B, s. 11 og {page}. {ABB4}#page={page}"
        for amps in settings:
            conditions = "24 V DC, 23 °C. Én positivt koblet kanal uten galvanisk skille. "
            if entry:
                steps = ((1.05, 3), (1.35, 0.5), (2, 0.1), (2.5, 0.012), (3, 0.002))
                conditions += ("Tidsstyrt utkobling. Typiske tider ved overskredet terskel, "
                               "trinnet med høyest overskredet terskel gjelder. "
                               "ABB angir at enheten ikke er beregnet for batteribufret forsyning.")
                points = [
                    _point(amps, f"T{i}", factor, time, time, "Typisk trinntid",
                           f"I > {_fmt(factor)} × In ved 23 °C. Punktet markerer terskelen.", above=True)
                    for i, (factor, time) in enumerate(steps, 1)
                ]
                yield dev.channel(amps, source, conditions, points)
            else:
                limit = {0.5: 8, 1: 4, 2: 2}.get(amps, 1.6 if amps <= 5 else 1.4)
                overload = "Ved 1,2 × In er utkoblingstiden typisk 3 s."
                short = f"Aktiv strømbegrensning typisk {_fmt(limit)} × In ved kortslutning."
                conditions += (f"{overload} {short} Typisk 0,01–1 s. "
                               "Batteribufret forsyning må avklares med ABB.")
                points = [
                    _point(amps, "OL", 1.2, 3, 3, "Typisk overlasttid", overload),
                    _point(amps, "LIM", limit, 0.01, 1, "Typisk ved strømbegrensning", short),
                ]
                yield dev.channel(amps, source, conditions, points, dc_limit_factor=limit)


def _phoenix():
    for code, channels in (("2905744", 8), ("2905743", 4)):
        url = PHOENIX + f"cbm-e{channels}-24dc05-10a-no-r-{code}"
        dev = _Device("Phoenix Contact", code, f"CBM E{channels} 24DC/0.5-10A NO-R", url,
                      channels, (0.5, 1, 2, 4, 6, 10), (16.5, 30), 10 * channels)
        source = f"Phoenix Contact {code}, Electrical properties / Load circuit / Shutdown time. {url}"
        overload = "1,1–1,3 × In, typisk 30 s (29,5–30,5 s)."
        short = "Over 1,3 × In, typisk 20 ms (5–50 ms). Den raske sonen starter over markert terskel."
        duty = ("80 A ved 40 °C krever dobbel IN+ med minst 2 × 6 mm². "
                "Maks. 60/50/40 A ved 50/60/70 °C." if channels == 8 else "Maks. 40 A ved 70 °C.")
        for amps in dev.settings:
            limit = 2 if amps <= 1 else 1.5
            conditions = (f"24 V DC. {overload} {short} Aktiv strømbegrensning typisk {_fmt(limit)} × In. "
                          f"{duty} Kortslutningskoblingsevne 300 A. Kontroller forankoblet sikring.")
            points = [
                _point(amps, "OL", 1.1, 29.5, 30.5, "Overlastområde", overload),
                _point(amps, "SC", 1.3, 0.005, 0.05, "I > 1,3 × In", short, above=True),
            ]
            yield dev.channel(amps, source, conditions, points, dc_limit_factor=limit,
                              dc_switching_capacity_a=300)

    for code, maximum, suffix in (("2906031", 4, "NO"), ("2906032", 10, "NO"),
                                  ("2908716", 10, "NO-C"), ("2910411", 10, "IOL")):
        name = f"CBMC E4 24DC/1-{maximum}A {suffix}"
        url = PHOENIX + f"cbmc-e4-24dc1-{maximum}a-{suffix.lower()}-{code}"
        dev = _Device("Phoenix Contact", code, name, url, 4, tuple(range(1, maximum + 1)), (18, 30), 4 * maximum)
        source = f"Phoenix Contact {code}, Electrical properties / Load circuit / Shutdown time. {url}"
        overload = "Utkobling ved 1,2–2 × In er oppgitt til 1 s."
        short = "Ved kortslutning over 2 × In er utkoblingstiden ≤ 10 ms. Punktet markerer terskelen."
        conditions = (f"24 V DC. {overload} {short} Kortslutningskoblingsevne 300 A. "
                      "Kontroller forankoblet sikring, temperatur og samlet strøm ved IN+.")
        for amps in dev.settings:
            points = [
                _point(amps, "OL", 1.2, 1, 1, "Oppgitt overlasttid", overload),
                _point(amps, "SC", 2, None, 0.01, "Kortslutning > 2 × In", short, above=True),
            ]
            yield dev.channel(amps, source, conditions, points, dc_switching_capacity_a=300)


def electronic_profiles():
    yield from _single_channel()
    yield from _abb_four_channel()
    yield from _phoenix()


def _valid(value):
    return type(value) in (int, float) and 0 < value < 1e30 and isfinite(value)


def _voltage_limits(data):
    limits = data.get("dc_voltage_range_v")
    if (isinstance(limits, (list, tuple)) and len(limits) == 2
            and all(map(_valid, limits)) and limits[0] <= limits[1]):
        return limits
    return ()


def voltage_conflict(data, voltage):
    """Only a documented mismatch is an error. Silence never confirms suitability."""
    limits = _voltage_limits(data)
    if limits and _valid(voltage) and not limits[0] <= voltage <= limits[1]:
        return (f"{_fmt(voltage)} V DC ligger utenfor vernets dokumenterte "
                f"driftsspenningsområde på {_fmt(limits[0])}–{_fmt(limits[1])} V DC.")
    return ""


def channel_details(data, *, include_rating=True):
    """Readouts for one installed channel. Re-selecting the profile also changes its evidence."""
    if not data.get("dc_trip_points") or not _valid(data.get("rating")):
        return []
    rows = [
        ("Produkt", " ".join(str(data[key]) for key in ("manufacturer", "model") if data.get(key))),
        ("Bestillingsnummer", data.get("order_code")),
        ("Antall kanaler", data.get("dc_channels")),
    ]
    if include_rating:
        rows.append(("Valgt kanalstrøm In", _fmt(data["rating"]) + " A"))
    limits = _voltage_limits(data)
    if limits:
        rows.append(("Driftsspenning", f"{_fmt(limits[0])}–{_fmt(limits[1])} V DC"))
    return [(title, value) for title, value in rows if value]


def display_points(data, system=None):
    """Discrete symbols in the current/time plot. Never use for pass/fail."""
    if (system not in (None, "", "DC") or data.get("operating_system") != "DC"
            or data.get("curve_invalidated_by") or data.get("_curve_warning")
            or not _valid(data.get("rating")) or not _valid(data.get("curve_setting_a"))
            or data["rating"] != data["curve_setting_a"]
            or data.get("ir_a") not in (None, "", data["rating"])
            or not isinstance(data.get("dc_trip_points"), list)
            or not str(data.get("curve_ref") or "").strip()):
        return ()
    voltage = data.get("voltage_v")
    limits = _voltage_limits(data)
    if voltage not in (None, "") and (
        not _valid(voltage) or not limits or not limits[0] <= voltage <= limits[1]
    ):
        return ()
    points = []
    labels = set()
    for row in data["dc_trip_points"]:
        if not isinstance(row, dict):
            return ()
        lo, hi = row.get("lower_s"), row.get("upper_s")
        if (not _valid(row.get("current_a")) or not _valid(hi)
                or not isinstance(row.get("above_threshold", False), bool)
                or lo is not None and (not _valid(lo) or lo > hi)
                or not all(isinstance(row.get(k), str) and row[k].strip()
                           for k in ("label", "outcome", "condition"))):
            return ()
        label = row["label"].strip()
        if label in labels:
            return ()
        labels.add(label)
        points.append(MCBTest(label, row["current_a"], lo, hi, row["outcome"],
                              row["condition"], data["curve_ref"],
                              lower_inclusive=lo is not None, upper_inclusive=True,
                              above_threshold=row.get("above_threshold", False)))
    return tuple(points)
