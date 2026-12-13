"""Drawing-only thermal bands for the original ABB XT1 TMD and Eaton 259077.

ABB 1SDC210099D0205 pp. 1/21, 1/24 and Eaton curve 051 use current
multiples of I1 and Ir respectively. Only the sampled cold thermal section
moves with this dial. Do not pass these points into time or margin checks.
"""
from functools import lru_cache

from engine import number


@lru_cache(maxsize=1)
def _originals():
    # Independent of the live catalogue, user profiles and project snapshots.
    from protective_catalog import _abb_tmax_xt1, _eaton_mccb

    return {row["data"]["order_code"]: row for row in (*_abb_tmax_xt1(), *_eaton_mccb())}


def rescaled_display(data, system=None):
    """Return (current A, low s, high s) triples missing from the regular plot.

    Accept the original device data, before compatible_data removes samples
    for a different Ir. Never replace an existing nominal band.
    """
    if (not isinstance(data, dict) or system not in (None, "AC", "AC3")
            or data.get("system") not in (None, "AC", "AC3")
            or not isinstance(data.get("order_code"), str) or data.get("_curve_warning")):
        return ()
    row = _originals().get(data["order_code"])
    if not row or any(data.get(k, row["id"]) != row["id"] for k in ("equipment_profile_id", "profile_id")):
        return ()
    original = row["data"]
    if (data.get("adjustable_ir") is not True or data.get("curve_time_kind") != "trip"
            or any(data.get(k) != v for k, v in original.items() if k != "description")
            or any(data.get(k) not in (None, "") for k in (
                "protection_model", "rating_plug", "curve_graphics", "instantaneous_a",
                "short_delay_s", "short_i2t", "tr_s", "ii_a", "isd_a", "characteristic",
                "rcd_type", "residual_ma", "reference_family",
            )) or data.get("curve_ir_independent")
            or any(number(data, k) not in (50, 60) for k in ("frequency", "frequency_hz")
                   if data.get(k) not in (None, ""))):
        return ()
    ir = number(data, "ir_a")
    low, high = original["thermal_setting_range_a"]
    if not ir or not low <= ir <= high:
        return ()
    invalidated = data.get("curve_invalidated_by")
    if original.get("trip_unit") == "TMD":
        # Only the three published I1 marks. I3 is fixed by the exact article.
        if invalidated or ir not in (low, round(.85 * high, 2), high) or data.get("magnetic_setting_range_a"):
            return ()
    else:
        # An Ii adjustment can invalidate the regular plot. The whole sampled
        # thermal section ends at 5.35 × Ir, below even the lowest Ii (6 × In).
        if data.get("trip_unit") or (invalidated and invalidated != ["magnetic_setting_a"]):
            return ()
        if invalidated or data.get("magnetic_setting_a") not in (None, ""):
            ii = number(data, "magnetic_setting_a")
            min_ii, max_ii = original["magnetic_setting_range_a"]
            if ii is None or not min_ii <= ii <= max_ii:
                return ()
    base = original["curve_setting_a"]
    if ir == base and not invalidated:
        return ()
    return tuple((a / base * ir, t_min, t_max) for a, t_min, t_max in original["curve_points"])
