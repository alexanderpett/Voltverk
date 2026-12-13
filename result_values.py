"""Shared labels for the results dock, CSV and proposed changes."""


def quantity(r, field):
    value = r.get(field)
    if value is None:
        cable = r.get("cable_reference_a")
        if (r["key"] == "endpoint_protection" and field == "actual"
                and r["status"] != "skipped" and isinstance(cable, (int, float))):
            marked = " < I4" if r.get("relation") == "below" else ""
            return f"Kabelref. {cable:.4g} A{marked}".replace(".", ",")
        return "—"
    if isinstance(value, (int, float)):
        unit = r.get("unit") or {
            "time": "s",
            "drop": "%",
            "capacity": "A",
            "rating": "A",
            "ampacity": "A",
            "protection": "A",
            "load": "A",
            "fault": "A",
            "ac_fault": "kA",
            "conversion": "kW",
            "i2": "A",
            "thermal": "A²s",
        }.get(r["key"], "")
        value = f"{value:.5g}".replace(".", ",") + (" " + unit if unit else "")
    if field == "actual" and r["key"] == "drop" and r.get("total_drop_v") is not None:
        return f"{r['total_drop_v']:.3g} V / {value}".replace(".", ",")
    return str(value)


def requirement(r):
    parts = [r.get("standard"), r.get("criterion_reference")]
    if (
        r.get("standard") not in (None, "", "Ikke angitt")
        and not r.get("criterion_reference")
        and r.get("status") in ("pass", "fail")
    ):
        parts.append("Punkt ikke angitt")
    return (
        " · ".join(dict.fromkeys(str(v) for v in parts if v and v != "Ikke angitt"))
        or "Kravgrunnlag ikke angitt"
    )
