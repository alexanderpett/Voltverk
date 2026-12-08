"""ABB S200M B/C/D AC variants with published order, fault-duty and trip data."""
from manufacturer_curves import (
    ABB_CURVES, ABB_D_THERMAL, ABB_PRICE_2026, ABB_PRODUCTS, ABB_SAMPLES,
    _mcb, abb_s202_operating_limit,
)


# ABB Bruttopreisliste 2026: S202M pp. 221–222, S203M p. 226, S204M p. 231.
# The B1 and B4 orders lie outside the 6–63 A range of the published B graph.
# Columns after the rated current are the printed 2P, 3P and 4P order codes.
_ORDERS = (
    ("B", 6, "2CDS272001R0065", "2CDS273001R0065", "2CDS274001R0065"),
    ("B", 10, "2CDS272001R0105", "2CDS273001R0105", "2CDS274001R0105"),
    ("B", 13, "2CDS272001R0135", "2CDS273001R0135", "2CDS274001R0135"),
    ("B", 16, "2CDS272001R0165", "2CDS273001R0165", "2CDS274001R0165"),
    ("B", 20, "2CDS272001R0205", "2CDS273001R0205", "2CDS274001R0205"),
    ("B", 25, "2CDS272001R0255", "2CDS273001R0255", "2CDS274001R0255"),
    ("B", 32, "2CDS272001R0325", "2CDS273001R0325", "2CDS274001R0325"),
    ("B", 40, "2CDS272001R0405", "2CDS273001R0405", "2CDS274001R0405"),
    ("B", 50, "2CDS272001R0505", "2CDS273001R0505", "2CDS274001R0505"),
    ("B", 63, "2CDS272001R0635", "2CDS273001R0635", "2CDS274001R0635"),
    ("C", 0.5, "2CDS272001R0984", "2CDS273001R0984", "2CDS274001R0984"),
    ("C", 1, "2CDS272001R0014", "2CDS273001R0014", "2CDS274001R0014"),
    ("C", 1.6, "2CDS272001R0974", "2CDS273001R0974", "2CDS274001R0974"),
    ("C", 2, "2CDS272001R0024", "2CDS273001R0024", "2CDS274001R0024"),
    ("C", 3, "2CDS272001R0034", "2CDS273001R0034", "2CDS274001R0034"),
    ("C", 4, "2CDS272001R0044", "2CDS273001R0044", "2CDS274001R0044"),
    ("C", 6, "2CDS272001R0064", "2CDS273001R0064", "2CDS274001R0064"),
    ("C", 8, "2CDS272001R0084", "2CDS273001R0084", "2CDS274001R0084"),
    ("C", 10, "2CDS272001R0104", "2CDS273001R0104", "2CDS274001R0104"),
    ("C", 13, "2CDS272001R0134", "2CDS273001R0134", "2CDS274001R0134"),
    ("C", 16, "2CDS272001R0164", "2CDS273001R0164", "2CDS274001R0164"),
    ("C", 20, "2CDS272001R0204", "2CDS273001R0204", "2CDS274001R0204"),
    ("C", 25, "2CDS272001R0254", "2CDS273001R0254", "2CDS274001R0254"),
    ("C", 32, "2CDS272001R0324", "2CDS273001R0324", "2CDS274001R0324"),
    ("C", 40, "2CDS272001R0404", "2CDS273001R0404", "2CDS274001R0404"),
    ("C", 50, "2CDS272001R0504", "2CDS273001R0504", "2CDS274001R0504"),
    ("C", 63, "2CDS272001R0634", "2CDS273001R0634", "2CDS274001R0634"),
    ("D", 0.5, "2CDS272001R0981", "2CDS273001R0981", "2CDS274001R0981"),
    ("D", 1, "2CDS272001R0011", "2CDS273001R0011", "2CDS274001R0011"),
    ("D", 1.6, "2CDS272001R0971", "2CDS273001R0971", "2CDS274001R0971"),
    ("D", 2, "2CDS272001R0021", "2CDS273001R0021", "2CDS274001R0021"),
    ("D", 3, "2CDS272001R0031", "2CDS273001R0031", "2CDS274001R0031"),
    ("D", 4, "2CDS272001R0041", "2CDS273001R0041", "2CDS274001R0041"),
    ("D", 6, "2CDS272001R0061", "2CDS273001R0061", "2CDS274001R0061"),
    ("D", 8, "2CDS272001R0081", "2CDS273001R0081", "2CDS274001R0081"),
    ("D", 10, "2CDS272001R0101", "2CDS273001R0101", "2CDS274001R0101"),
    ("D", 13, "2CDS272001R0131", "2CDS273001R0131", "2CDS274001R0131"),
    ("D", 16, "2CDS272001R0161", "2CDS273001R0161", "2CDS274001R0161"),
    ("D", 20, "2CDS272001R0201", "2CDS273001R0201", "2CDS274001R0201"),
    ("D", 25, "2CDS272001R0251", "2CDS273001R0251", "2CDS274001R0251"),
    ("D", 32, "2CDS272001R0321", "2CDS273001R0321", "2CDS274001R0321"),
    ("D", 40, "2CDS272001R0401", "2CDS273001R0401", "2CDS274001R0401"),
    ("D", 50, "2CDS272001R0501", "2CDS273001R0501", "2CDS274001R0501"),
    ("D", 63, "2CDS272001R0631", "2CDS273001R0631", "2CDS274001R0631"),
)
_MAGNETIC = {"B": (3, 5), "C": (5, 10), "D": (10, 20)}
_PRODUCT_URLS = {
    sku: f"https://new.abb.com/products/{sku}/s20{poles}m-{char.lower()}{str(amps).replace('.', '-')}"
    for char, amps, *codes in _ORDERS for poles, sku in enumerate(codes, start=2)
}


def abb_operating_limit(data):
    """Read the maximum operating voltage for a known ABB order, including saved projects."""
    sku = str(data.get("order_code") or "").strip().upper()
    if str(data.get("manufacturer") or "").strip().casefold() == "abb" and sku in _PRODUCT_URLS:
        return 440, _PRODUCT_URLS[sku]
    return abb_s202_operating_limit(data)


def abb_profiles():
    """S200M selections matching the AC ranges in ABB 9AKK107991A8329, pp. 1/4 and 1/7."""
    rows = []
    for char, amps, *codes in _ORDERS:
        samples = ABB_D_THERMAL if char == "D" else ABB_SAMPLES[char]
        for poles, sku in enumerate(codes, start=2):
            model = f"S20{poles}M-{char}{amps:g}"
            order_page = {2: 221 if amps in (1, 2, 3, 4) else 222, 3: 226, 4: 231}[poles]
            equipment_ref = ABB_PRICE_2026.split("#")[0] + f"#page={order_page}"
            row = _mcb(
                "ABB-" + model, "ABB", model, sku, amps, poles, char, samples, _MAGNETIC[char],
                equipment_ref, ABB_PRODUCTS + "#page=14", ABB_CURVES + "#page=7",
                "ABB S200M. Termisk utløsekurve for kaldt vern ved 30 °C, 50/60 Hz AC. "
                "Magnetiske terskler iht. ABB 9AKK107991A8329, s. 1/4.",
                breaking_ka=10,
            )
            row["data"].update(description=f"S200M · {poles} beskyttede poler · {char}",
                               max_operating_ac_v=440, max_operating_ac_ref=_PRODUCT_URLS[sku],
                               icu_ka=15, icu_voltage="440 V AC, 50/60 Hz",
                               icu_standard="IEC/EN 60947-2", icu_ref=_PRODUCT_URLS[sku])
            rows.append(row)
    return rows
