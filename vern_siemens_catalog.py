"""Siemens 5SL6 four-pole miniature circuit breakers in LV 10, April 2022."""

from manufacturer_curves import SIEMENS_CATALOG, SIEMENS_MANUAL, _siemens_mcb


# The 4P column is on printed page 3/13; rated currents are on the facing
# page 3/12. The neighbouring 3P+N column has different order numbers.
_FOUR_POLE_ARTICLES = (
    # In (A), B,           C
    (0.3, None,         "5SL6414-7"),
    (0.5, None,         "5SL6405-7"),
    (1,   None,         "5SL6401-7"),
    (1.6, None,         "5SL6415-7"),
    (2,   None,         "5SL6402-7"),
    (3,   None,         "5SL6403-7"),
    (4,   None,         "5SL6404-7"),
    (6,   "5SL6406-6", "5SL6406-7"),
    (8,   None,         "5SL6408-7"),
    (10,  "5SL6410-6", "5SL6410-7"),
    (13,  "5SL6413-6", "5SL6413-7"),
    (16,  "5SL6416-6", "5SL6416-7"),
    (20,  "5SL6420-6", "5SL6420-7"),
    (25,  "5SL6425-6", "5SL6425-7"),
    (32,  "5SL6432-6", "5SL6432-7"),
    (40,  "5SL6440-6", "5SL6440-7"),
    (50,  "5SL6450-6", "5SL6450-7"),
    (63,  "5SL6463-6", "5SL6463-7"),
)


def siemens_profiles():
    """Yield documented 4P articles with the Siemens B or C tripping band."""
    catalog = SIEMENS_CATALOG.partition("#")[0] + "#page=17"
    for amps, b_code, c_code in _FOUR_POLE_ARTICLES:
        for characteristic, code in (("B", b_code), ("C", c_code)):
            if code is None:
                continue
            profile = _siemens_mcb(4, amps, characteristic, code)
            profile["data"].update(equipment_ref=catalog, icn_ref=SIEMENS_MANUAL + "#page=67")
            yield profile
