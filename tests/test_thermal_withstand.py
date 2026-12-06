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

    def test_source_reference_and_path_changes_invalidate_equal_current_ranges(self):
        p = thermal_fixture()
        cable = p["edges"][-1]["data"]
        source = p["nodes"][0]["data"]
        for row in thermal_rows(p).values():
            bind_energy(cable, row)
        before = thermal_rows(p)
        p["nodes"][0]["name"] = "Ny visningstittel for samme kilde"
        self.assertTrue(all(r["status"] == "pass" for r in thermal_rows(p).values()))

        source["loop_source_ref"] = "Revidert kildestudie LPE med uendret verdi"
        after = thermal_rows(p)
        for role in (PHASE, PE):
            with self.subTest(role=role, change="source reference"):
                self.assertEqual(after[role]["fault_ranges_a"]["LPE"]["max_a"],
                                 before[role]["fault_ranges_a"]["LPE"]["max_a"])
                self.assertEqual(after[role]["status"], "pending")
        source["loop_source_ref"] = "Synthetic LPE"
        self.assertTrue(all(r["status"] == "pass" for r in thermal_rows(p).values()))

        p["nodes"].append(dict(id="J", kind="junction_box", name="J", data={}))
        p["edges"][0]["target"] = "J"
        p["edges"].append(dict(id="alt", source="J", target="Q", data=dict(kind="wire")))
        after = thermal_rows(p)
        for role in (PHASE, PE):
            with self.subTest(role=role, change="path"):
                self.assertEqual(after[role]["fault_ranges_a"], before[role]["fault_ranges_a"])
                self.assertEqual(after[role]["status"], "pending")
                bind_energy(cable, after[role])
        self.assertTrue(all(r["status"] == "pass" for r in thermal_rows(p).values()))

    def test_legacy_binding_requires_reconfirmation_with_saved_energy_intact(self):
        p = thermal_fixture()
        cable = p["edges"][-1]["data"]
        for role, row in thermal_rows(p).items():
            bind_energy(cable, row)
            cable[role + "_binding"].pop("path")
        for row in thermal_rows(p).values():
            self.assertEqual(row["status"], "pending")
            self.assertEqual(row["reported_i2t_a2s"], 100000)
            self.assertIn("Bekreft I²t-grunnlag", row["detail"])
            bind_energy(cable, row)
        self.assertTrue(all(r["status"] == "pass" for r in thermal_rows(p).values()))

    def test_ac_energy_cannot_override_documented_voltage_and_breaking_duty(self):
        p = thermal_fixture()
        device = p["nodes"][1]["data"]
        device.update(icn_ka=4, icn_standard="IEC/EN 60898-1", icn_ref="Test duty at 230 V",
                      max_operating_ac_v=240, max_operating_ac_ref="Highest nominal operating voltage")
        cable = p["edges"][-1]["data"]
        for row in thermal_rows(p).values():
            bind_energy(cable, row)
        self.assertTrue(all(r["status"] == "pass" for r in thermal_rows(p).values()))

        device["max_operating_ac_v"] = 200
        self.assertTrue(all("available_energy_binding" not in r for r in thermal_rows(p).values()))
        device.update(max_operating_ac_v=240, icn_ka=2)
        rows = thermal_rows(p)
        self.assertNotIn("available_energy_binding", rows[PHASE])
        self.assertIn("available_energy_binding", rows[PE])
        device["icn_ka"] = 1
        self.assertTrue(all("available_energy_binding" not in r for r in thermal_rows(p).values()))

    def test_multipole_breaking_rating_is_not_an_individual_pole_rating(self):
        p = thermal_fixture()
        device = p["nodes"][1]["data"]
        device.update(poles=2, icu_ka=4, icu_standard="IEC/EN 60947-2", icu_ref="Test two-pole duty",
                      icu_voltage="230 V AC, 50/60 Hz", ics_ka=1, ics_ref="Test two-pole service capacity")
        available = thermal_rows(p)
        for row in available.values():
            bind_energy(p["edges"][-1]["data"], row)
        self.assertTrue(all(r["status"] == "pass" for r in thermal_rows(p).values()))

        device.update(icn1_ka=1, icn1_voltage="230 V AC, 50/60 Hz", icn1_ref="Individual pole test")
        rows = thermal_rows(p)
        for role in (PHASE, PE):
            self.assertNotIn("available_energy_binding", rows[role])
            self.assertIn("LPE: Ik,maks", rows[role]["detail"])

    def test_duty_between_icn_and_icu_requires_applicable_energy_standard(self):
        p = thermal_fixture()
        device = p["nodes"][1]["data"]
        device.update(icn_ka=2, icn_standard="IEC/EN 60898-1", icn_ref="Test Icn",
                      icu_ka=4, icu_standard="IEC/EN 60947-2", icu_ref="Test Icu",
                      icu_voltage="230 V AC, 50/60 Hz")
        rows = thermal_rows(p)
        self.assertNotIn("available_energy_binding", rows[PHASE])
        self.assertIn("Icn 2000 A, Icu 4000 A", rows[PHASE]["detail"])
        self.assertIn("avhenger av produktstandarden", rows[PHASE]["detail"])
        self.assertIn("available_energy_binding", rows[PE])

        device["icn_ka"] = 3
        self.assertIn("available_energy_binding", thermal_rows(p)[PHASE])
        device.update(icn_ka=2, icn_voltage="400 V AC, 50/60 Hz")
        self.assertIn("available_energy_binding", thermal_rows(p)[PHASE])

    def test_omitted_lpe_loop_cannot_bind_phase_or_pe_energy(self):
        p = thermal_fixture()
        for row in thermal_rows(p).values():
            bind_energy(p["edges"][-1]["data"], row)
        for change in ("skip_loop_fault", "disabled_checks"):
            with self.subTest(change=change):
                if change == "skip_loop_fault":
                    p["edges"][-1]["data"][change] = True
                else:
                    p["settings"][change] = ["loop_fault"]
                rows = thermal_rows(p)
                for role in (PHASE, PE):
                    self.assertNotIn("LPE", rows[role]["fault_ranges_a"])
                    self.assertNotIn("available_energy_binding", rows[role])
                p["edges"][-1]["data"].pop(change, None)
                p["settings"].pop(change, None)

    def test_transformer_pe_requires_its_own_secondary_earthing_and_fault_study(self):
        p = thermal_fixture()
        primary = p["nodes"][0]["data"]
        primary.update(system="AC3", voltage=690)
        secondary = dict(output_system="AC3", output_voltage=400, output_frequency=50,
                         output_network_secondary="Y", output_network_neutral="N", output_earthing="TN-S",
                         output_ref="Prøvedata for sekundærvikling", input_ref="Prøvedata for primærvikling",
                         efficiency=.98, input_pf=.95)
        study_data = apply_study({}, "AC3", 400, "LPE",
                                 dict(voltage=230, reference="Transformer secondary LPE",
                                      max=dict(mode="ik", c=1.05, ik=1.5, pf=.9),
                                      min=dict(mode="ik", c=.95, ik=.75, pf=.9)))
        secondary.update({k: v for k, v in study_data.items() if k.startswith("loop_")})
        p["nodes"].append(dict(id="T", kind="transformer", name="T", data=secondary))
        p["edges"][0]["source"] = "T"
        p["edges"].append(dict(id="primary", source="S", target="T", data=dict(kind="wire")))
        cable = p["edges"][1]["data"]
        cable["phase"] = "L1-N"
        study = thermal_rows(p)
        self.assertIn("available_energy_binding", study[PE])
        self.assertNotIn("available_energy_binding", study[PHASE])  # LN is a separate study.
        binding = study[PE]["available_energy_binding"]
        self.assertEqual(binding["source"], "@output:T")
        self.assertEqual(binding["device"], "Q")
        self.assertEqual(binding["ranges"]["LPE"]["source_reference"], "Transformer secondary LPE")
        self.assertAlmostEqual(binding["ranges"]["LPE"]["max_a"], 1500)
        bind_energy(cable, study[PE])
        self.assertEqual(thermal_rows(p)[PE]["status"], "pass")

        for change, value in (("output_earthing", ""), ("output_earthing", "IT"), ("loop_u", 690),
                              ("loop_source_ref", ""), ("output_ref", "")):
            with self.subTest(change=change, value=value):
                old = secondary[change]
                secondary[change] = value
                self.assertNotIn("available_energy_binding", thermal_rows(p)[PE])
                secondary[change] = old
        p["nodes"][0]["id"] = "S-reserve"
        p["edges"][2]["source"] = "S-reserve"
        alternate = thermal_rows(p)[PE]
        self.assertEqual(alternate["fault_ranges_a"], study[PE]["fault_ranges_a"])
        self.assertEqual(alternate["status"], "pending")
        bind_energy(cable, alternate)
        self.assertEqual(thermal_rows(p)[PE]["status"], "pass")

        for key, changed in (("pe_k", 200), ("pe_i2t", 90000)):
            old = cable[key]
            cable[key] = changed
            self.assertEqual(thermal_rows(p)[PE]["status"], "pending")
            cable[key] = old
        cable["pe_area"] = 1.5
        self.assertEqual(thermal_rows(p)[PE]["status"], "pending")
        bind_energy(cable, thermal_rows(p)[PE])
        reduced = thermal_rows(p)[PE]
        self.assertEqual((reduced["status"], reduced["limit"]), ("fail", 69696))

        p["edges"][0].update(source="Q", target="T")
        p["edges"][1]["source"] = "T"
        p["edges"][2]["target"] = "Q"
        self.assertNotIn("available_energy_binding", thermal_rows(p)[PE])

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

        device.update(icu_voltage="100 V DC, aktuell polkobling", icu_ref="Test duty")
        self.assertNotIn("available_energy_binding", rows()[PHASE])
        device.update(icu_voltage="110 V DC", icu_ka=3, icu_standard="IEC/EN 60947-2")
        self.assertNotIn("available_energy_binding", rows()[PHASE])
        device["icu_ka"] = 3.5
        self.assertIn("available_energy_binding", rows()[PHASE])
        for source_type in ("rectifier", "dc_converter"):
            with self.subTest(source_type=source_type):
                p["nodes"][0]["data"]["source_type"] = source_type
                self.assertNotIn("available_energy_binding", rows()[PHASE])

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
