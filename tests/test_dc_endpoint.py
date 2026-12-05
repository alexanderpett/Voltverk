"""Pole-to-pole DC endpoint evidence stays attached to the actual source, cable and device."""
import unittest

from engineering import evaluate


def node(uid, kind, **data):
    return dict(id=uid, name=uid, kind=kind, x=0, y=0, data=data)


def cable(uid, source, target, **data):
    return dict(id=uid, source=source, target=target, data=data)


def circuit():
    return {
        "settings": {"scenario": "Batteridrift", "scenarios": {"Batteridrift": {}}},
        "nodes": [
            node("DC1", "source", system="DC", voltage=110, dc_umin=100, dc_rmax=.10,
                 dc_ref="Batteristudie B1, laveste ladetilstand"),
            node("Q1", "breaker", rating=32, operating_system="DC", trip_a=400, trip_s=.18,
                 trip_ref="Total brytetid ved DC", dc_trip_voltage=110, dc_trip_max_a=800,
                 dc_connection_ref="Polkopling 2P og L/R i samsvar med produsentdata"),
            node("L1", "load", kw=.4),
        ],
        "edges": [
            cable("link", "DC1", "Q1", kind="wire"),
            cable("W1", "Q1", "L1", length=50, area=10, dc_rho_max=.01, dc_return_path="equal",
                  endpoint_time_limit=.2, endpoint_time_ref="Prosjekt §3",
                  time_limit=.2, time_rule_ref="Prosjekt §3", time_case="Batteridrift",
                  time_source_ref="Batteritest gjennom hele brytetiden", time_device_id="Q1", time_fault_kind="DC"),
        ],
    }


def row(project, key="endpoint_protection", uid="W1"):
    return next(r for r in evaluate(project) if r["scope"] == "edge" and r["id"] == uid and r["key"] == key)


class DCEndTests(unittest.TestCase):
    def test_qualified_guarantee_and_no_ad_hoc_default_time(self):
        project = circuit()
        r = row(project)
        self.assertEqual((r["ik_min_a"], r["pickup_a"], r["upper_s"], r["required_s"]),
                         (500, 400, .18, .2))
        self.assertEqual((r["time_kind"], r["pickup_status"], r["time_status"], r["status"]),
                         ("total_clearing", "pass", "pass", "pass"))
        self.assertEqual((r["device_id"], r["end_node_id"]), ("Q1", "L1"))
        d = project["edges"][-1]["data"]
        for key in ("endpoint_time_limit", "endpoint_time_ref", "time_limit", "time_rule_ref"):
            del d[key]
        self.assertIsNone(row(project)["required_s"])
        self.assertEqual(row(project)["status"], "pending")
        d.update(endpoint_time_limit=.05, endpoint_time_ref="Kundekrav")
        self.assertEqual(row(project)["status"], "pending")

    def test_below_pickup_and_power_source_sustain(self):
        project = circuit()
        project["nodes"][1]["data"]["trip_a"] = 501
        self.assertEqual(row(project)["pickup_status"], "pending")
        self.assertIsNone(row(project)["upper_s"])
        self.assertNotEqual(row(project, "time")["status"], "pass")
        project["nodes"][1]["data"]["trip_a"] = 400
        d = project["edges"][1]["data"]
        for field, value in (("time_source_ref", ""), ("time_case", "Annet"),
                             ("time_device_id", "Q2"), ("time_fault_kind", "LPE")):
            with self.subTest(field=field):
                original = d[field]
                d[field] = value
                self.assertEqual(row(project)["status"], "pending")
                self.assertNotEqual(row(project, "time")["status"], "pass")
                d[field] = original

    def test_wrong_dc_product_voltage_connection_and_invalidated_settings(self):
        project = circuit()
        d = project["nodes"][1]["data"]
        for field, value in (("operating_system", "AC"), ("dc_trip_voltage", 220),
                             ("dc_connection_ref", ""), ("curve_invalidated_by", ["ir_a"])):
            with self.subTest(field=field):
                old = d.get(field)
                d[field] = value
                self.assertEqual(row(project)["status"], "pending")
                self.assertNotEqual(row(project, "time")["status"], "pass")
                d[field] = old
        d.update(icu_ka=10, icu_voltage="60 V DC, kobling iht. datablad", icu_ref="Merkeskilt")
        self.assertIsNone(row(project)["upper_s"])
        d.update(icu_voltage="110 V DC", icu_ka=.4)
        self.assertIsNone(row(project)["upper_s"])

    def test_return_qualification_propagates_within_its_branch(self):
        project = circuit()
        project["nodes"].append(node("T1", "board", existing_a=0))
        project["edges"][0] = cable("W0", "DC1", "T1", length=50, area=10, dc_rho_max=.01)
        project["edges"].append(cable("l0", "T1", "Q1", kind="wire"))
        self.assertIsNone(row(project)["ik_min_a"])
        self.assertEqual(row(project, "time")["status"], "pending")
        project["edges"][0]["data"]["dc_return_path"] = "other"
        self.assertIsNone(row(project)["ik_min_a"])
        self.assertIsNone(row(project, "fault").get("actual"))
        project["edges"][0]["data"]["dc_return_path"] = "equal"
        self.assertAlmostEqual(row(project)["ik_min_a"], 100 / .3)
        project["edges"][-1]["data"]["kind"] = "wire"
        project["settings"]["disabled_checks"] = ["fault"]
        self.assertIsNone(row(project)["ik_min_a"])

    def test_dc_magnetic_upper_pickup_is_not_a_total_clearing_time(self):
        project = circuit()
        d = project["nodes"][1]["data"]
        for field in ("trip_a", "trip_s", "trip_ref"):
            d.pop(field)
        d.update(instantaneous_a=[150, 250], curve_ref="DC-terskel fra datablad")
        r = row(project)
        self.assertEqual((r["pickup_a"], r["pickup_status"], r["status"]), (250, "pass", "pending"))
        self.assertIsNone(r["upper_s"])
        d["operating_system"] = "AC"
        self.assertIsNone(row(project)["pickup_a"])

    def test_single_time_point_is_not_extrapolated_to_a_larger_current(self):
        project = circuit()
        d = project["nodes"][1]["data"]
        d.pop("dc_trip_max_a")
        self.assertEqual(row(project)["pickup_status"], "pass")
        self.assertIsNone(row(project)["upper_s"])
        self.assertEqual(row(project, "time")["status"], "pending")
        d["trip_a"] = 500
        self.assertEqual(row(project)["upper_s"], .18)
        for bound in (499, "feil", True):
            d["dc_trip_max_a"] = bound
            self.assertIsNone(row(project)["upper_s"])

    def test_external_time_cannot_certify_known_ac_only_device_on_dc(self):
        project = circuit()
        project["nodes"][1]["data"]["operating_system"] = "AC"
        project["edges"][1]["data"].update(time=.10, time_ref="Ekstern tid", time_fault_a=500)
        self.assertEqual(row(project, "time")["status"], "pending")

    def test_external_total_time_is_scoped_to_endpoint_and_active_case(self):
        project = circuit()
        d = project["nodes"][1]["data"]
        for key in ("trip_a", "trip_s", "trip_ref"):
            d.pop(key)
        e = project["edges"][1]["data"]
        e.update(time=.12, time_ref="Batteristudie tabell 3", time_fault_a=500)
        measured = row(project)
        self.assertEqual((measured["upper_s"], measured["time_status"]), (.12, "pass"))
        self.assertEqual(measured["pickup_status"], "pending")
        e["time_fault_a"] = 490
        self.assertIsNone(row(project)["upper_s"])
        self.assertNotEqual(row(project, "time")["status"], "pass")

    def test_current_limited_supply_requires_duration_case(self):
        project = circuit()
        project["nodes"][0]["data"]["source_type"] = "rectifier"
        project["edges"][1]["data"]["time_source_ref"] = ""
        self.assertIsNone(row(project)["ik_min_a"])
        self.assertIsNone(row(project)["upper_s"])
        project["edges"][1]["data"]["time_source_ref"] = "Feilforløp ved laveste forsyning, 0,3 s"
        self.assertEqual(row(project)["status"], "pass")
