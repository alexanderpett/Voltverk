"""Exercise the full desktop calculation path with both current paths and energy records."""
import json
from pathlib import Path
import unittest

from engineering import evaluate
from thermal_withstand import PHASE, PE, bind_energy, material_row
from upstream import apply_study


def thermal_fixture():
    """230 V L–N TN-S, independent source and conductor impedances for L–N and L–PE."""
    source = dict(system="AC1", voltage=230, frequency=50, earthing="TN-S",
                  network_ground="neutral", network_neutral="N", network_pair="LN")
    for kind, high in (("LN", 3), ("LPE", 1.5)):
        source = apply_study(source, "AC1", 230, kind, dict(voltage=230, reference=f"Synthetic {kind}",
                             max=dict(mode="ik", c=1.05, ik=high, pf=.9),
                             min=dict(mode="ik", c=.95, ik=high/2, pf=.9)))
    device = dict(manufacturer="Test", model="Q-test", equipment_ref="Test device and conditions",
                  poles=1, rating=16, operating_system="AC", icn_voltage="230 V AC, 50/60 Hz")
    cable = dict(kind="cable", length=20, area=4, adiabatic_k=143, adiabatic_ref="XLPE, rated temperatures",
                 let_through_i2t=100000, let_through_i2t_ref="Test upper total energy for phase faults",
                 earth_roles="PE", pe_area=2.5, pe_k=176, pe_thermal_ref="Separate insulated PE",
                 pe_i2t=100000, pe_i2t_ref="Test upper total energy for LPE",
                 neutral_same=True, neutral_ref="Physical neutral matches phase",
                 ac_r_cold=4.5, ac_r_hot=5.5, ac_cable_ref="AC phase per conductor", x_ohm_km=.08,
                 loop_kind="LPE", loop_r_hot=13, loop_r_cold=10, loop_x=.14, loop_ref="PE loop hot and cold")
    def node(i, kind, d):
        return dict(id=i, kind=kind, name=i, data=d)
    return dict(name="Test", settings={"scenario": "Normal"}, nodes=[node("S", "source", source),
                node("Q", "breaker", device), node("L", "load", dict(kw=1, pf=1))],
                edges=[dict(id="V", source="S", target="Q", data=dict(kind="wire")),
                       dict(id="W", source="Q", target="L", data=cable)])


def thermal_rows(p, edge="W"):
    return {r["key"]: r for r in evaluate(p) if r["id"] == edge and r["key"] in (PHASE, PE)}


class ThermalWithstand(unittest.TestCase):
    def test_shipped_c16(self):
        p = json.loads((Path(__file__).resolve().parents[1] / "examples/Automatsikring-C16.voltverk").read_text())
        rows = thermal_rows(p, "W1")
        for key, limit in ((PHASE, 327184), (PE, 193600)):
            self.assertEqual((rows[key]["limit"], rows[key]["actual"], rows[key]["status"]), (limit, None, "pending"))
            self.assertIn("C20/16", rows[key]["product_energy_curve"])
            self.assertNotIn("available_energy_binding", rows[key])
        self.assertEqual(set(rows[PHASE]["fault_ranges_a"]), {"3P"})
        self.assertAlmostEqual(rows[PHASE]["fault_ranges_a"]["3P"]["min_a"], 669.2691894301844)
        self.assertAlmostEqual(rows[PHASE]["fault_ranges_a"]["3P"]["max_a"], 3000)
        self.assertEqual(rows[PE]["fault_ranges_a"], {})

    def test_scoped_upper_energy_for_phase_and_pe(self):
        p = thermal_fixture()
        d = p["edges"][-1]["data"]
        for energy, expected in ((100000, ("pass", "pass")), (193600, ("pass", "pass")),
                                 (200000, ("pass", "fail")), (330000, ("fail", "fail"))):
            d.update(let_through_i2t=energy, pe_i2t=energy)
            rows = thermal_rows(p)
            self.assertEqual([r["status"] for r in rows.values()], ["pending"]*2)
            self.assertEqual(set(rows[PHASE]["fault_ranges_a"]), {"LN", "LPE"})
            self.assertEqual(set(rows[PE]["fault_ranges_a"]), {"LPE"})
            self.assertAlmostEqual(rows[PHASE]["fault_ranges_a"]["LN"]["max_a"], 3000)
            self.assertAlmostEqual(rows[PE]["fault_ranges_a"]["LPE"]["max_a"], 1500)
            for row in rows.values():
                bind_energy(d, row)
            rows = thermal_rows(p)
            self.assertEqual((rows[PHASE]["status"], rows[PE]["status"]), expected)
            self.assertEqual(rows[PE]["actual"], energy)

    def test_never_reuse_wrong_device_case_setting_or_geometry(self):
        p = thermal_fixture()
        d = p["edges"][-1]["data"]
        for row in thermal_rows(p).values():
            bind_energy(d, row)
        for data, key, changed in ((p["settings"], "scenario", "Reserve"),
                                  (p["nodes"][1]["data"], "model", "Other device"),
                                  (p["nodes"][1]["data"], "magnetic_setting_a", 700),
                                  (d, "length", 120), (d, "loop_r_hot", 34)):
            old = data.get(key)
            data[key] = changed
            for row in thermal_rows(p).values():
                self.assertNotEqual(row["status"], "pass", key)
            if old is None:
                del data[key]
            else:
                data[key] = old
        self.assertEqual(thermal_rows(p)[PHASE]["status"], "pass")
        del d["pe_i2t_ref"]
        self.assertEqual(thermal_rows(p)[PE]["status"], "pending")
        d["pe_i2t"] = 400000
        self.assertIn("overstiger", thermal_rows(p)[PE]["detail"])
        d["loop_kind"] = "LL"
        self.assertNotIn("available_energy_binding", thermal_rows(p)[PHASE])

    def test_dc_external_near_maximum_and_pole_wiring_are_required(self):
        from test_dc_endpoint import circuit
        p = circuit()
        data = p["edges"][-1]["data"]
        device = p["nodes"][1]["data"]
        data.update(adiabatic_k=143, adiabatic_ref="Cu temperatures", let_through_i2t=50000,
                    let_through_i2t_ref="External total DC energy, 110 V, 2P, specified L/R",
                    earth_roles="PE", pe_area=4, pe_k=143, pe_thermal_ref="PE temperatures")
        device.update(model="DC-Q32", equipment_ref="DC device", icu_voltage="125 V DC")
        def rows():
            return thermal_rows(p, "W1")
        self.assertNotIn("available_energy_binding", rows()[PHASE])
        data.update(dc_i2t_ik_max_a=3500, dc_i2t_ik_ref="Near-end maximum, battery full charge")
        for key, value in (("dc_i2t_ik_max_a",450), ("dc_i2t_ik_ref",""), ("dc_return_path","other")):
            old = data[key]
            data[key] = value
            self.assertNotIn("available_energy_binding", rows()[PHASE], key)
            data[key] = old
        current = rows()
        self.assertEqual(current[PHASE]["fault_ranges_a"]["DC"]["min_a"], 500)
        self.assertEqual(current[PHASE]["fault_ranges_a"]["DC"]["max_a"], 3500)
        self.assertIn("DC-jordfeil", current[PE]["detail"])
        bind_energy(data, current[PHASE])
        self.assertEqual(rows()[PHASE]["status"], "pass")
        for key, value in (("dc_connection_ref",""), ("icu_voltage","100 V DC"), ("operating_system","AC")):
            old = device[key]
            device[key] = value
            self.assertEqual(rows()[PHASE]["status"], "pending", key)
            device[key] = old

    def test_material_reference_is_independent_of_fault_evidence(self):
        p = thermal_fixture()
        e = p["edges"][-1]
        e["data"]["cable_product"] = {"area": 6}
        self.assertIsNone(material_row(e, PHASE)["limit"])
        self.assertEqual(material_row(e, PE)["limit"], 193600)
        del e["data"]["earth_roles"]
        self.assertIsNone(material_row(e, PE)["limit"])
        e["data"]["pe_k"] = float("inf")
        self.assertIsNone(material_row(e, PE)["limit"])
