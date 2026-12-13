"""Exercise the public evaluator at the limits of its standards coverage."""
import unittest

from engineering import evaluate
from overload import IEC_OVERLOAD_RULE
from project import new_project


def circuit(*, motor=False):
    project = new_project("Normprøve")
    project["settings"]["defaults"].update(system="AC3", voltage=400, frequency=50, earthing="TN-S")
    load = {"kw": 5, "pf": 1}
    if motor:
        project["settings"]["defaults"]["standard_profile"] = "offshore"
        load.update(ex_type="Ex eb", ex_te_s=8, ex_ia_in=6.5, ex_motor_ref="Prøvesertifikat M",
                    ex_trip_s=7.5, ex_trip_ia_in=6.5, ex_trip_ref="Prøverapport Q ved aktiv innstilling",
                    ex_protection_id="Q")
    project["nodes"] = [
        dict(id="S", name="S", kind="source", data={}),
        dict(id="Q", name="Q", kind="motor_protection" if motor else "breaker",
             data=dict(rating=16, i2_a=23.2, i2_ref="Prøvedata Q")),
        dict(id="L", name="Boligkvarter", kind="motor" if motor else "load", data=load),
    ]
    project["edges"] = [
        dict(id="W", source="S", target="Q", data=dict(kind="wire")),
        dict(id="C", source="Q", target="L", data=dict(kind="cable", length=15, area=4, iz=20)),
    ]
    return project


def results(project):
    return {(row["id"], row["key"]): row for row in evaluate(project)}


def insert_converter(project, kind, voltage):
    project["nodes"].append(dict(id="V", name="V", kind=kind,
                                data=dict(output_system="AC3", output_voltage=voltage,
                                          output_frequency=50, output_earthing="TN-S", efficiency=.98,
                                          input_ref="Prøvedata for inngang", input_pf=.95,
                                          output_ref="Prøvedata for utgang")))
    project["edges"][-1]["source"] = "V"
    project["edges"].append(dict(id="V-in", source="Q", target="V", data=dict(kind="wire")))


class NormStress(unittest.TestCase):
    def test_declared_823_overload_rejects_general_iec_pass(self):
        p = circuit()
        p["settings"]["defaults"].update(standard_profile="custom", standard="NEK 400:2022; IEC 60364")
        rows = results(p)
        self.assertEqual(rows["C", "protection"]["status"], "pass")
        self.assertEqual(rows["C", "i2"]["criterion_reference"], IEC_OVERLOAD_RULE)
        self.assertEqual(rows["C", "i2"]["status"], "pass")
        self.assertEqual(rows["C", "i2"]["limit"], 29)

        citation = "NEK 400-8-823:2022, 823.431.3.1"
        cable = p["edges"][-1]["data"]
        cable.update(i2_factor=1.0, i2_rule_ref=citation)
        rows = results(p)
        self.assertEqual(rows["C", "protection"]["status"], "pass")
        strict = rows["C", "i2"]
        self.assertEqual(strict["status"], "fail")
        self.assertEqual(strict["actual"], 23.2)
        self.assertEqual(strict["limit"], 20)
        self.assertEqual(strict["criterion_reference"], citation)
        self.assertIn("NEK 400:2022", strict["standard"])
        cable["iz"] = 23.2
        self.assertEqual(results(p)["C", "i2"]["status"], "pass")

    def test_nek_small_cable_keeps_unresolved_national_review_visible(self):
        p = circuit()
        for profile in ("base", "quarters"):
            with self.subTest(profile=profile):
                p["settings"]["defaults"]["standard_profile"] = profile
                rows = results(p)
                self.assertEqual(rows["C", "i2"]["status"], "pass")
                small = rows["C", "nek_small_wiring"]
                self.assertEqual(small["status"], "pending")
                self.assertEqual(small["actual"], 4)
                self.assertIn("NEK 400:2026", small["standard"])
        p["settings"]["defaults"]["standard_profile"] = "offshore"
        rows = results(p)
        self.assertNotIn(("C", "nek_small_wiring"), rows)
        self.assertEqual(rows["C", "i2"]["standard_profile"], "offshore")

    def test_offshore_label_does_not_provide_earthing_evidence(self):
        p = circuit(motor=True)
        cable = p["edges"][-1]["data"]
        cable.update(earth_roles="PE/IS/IE", earth_ie_ref="Instrumentjordskjema IE-01",
                     pe_area=4, pe_k=100, pe_i2t=100000, pe_thermal_ref="Materialdata PE",
                     pe_i2t_ref="Oppgitt energi uten verifisert feiltilfelle")
        rows = results(p)
        for key in ("earth_pe", "earth_is", "pe_adiabatic"):
            with self.subTest(key=key):
                self.assertEqual(rows["C", key]["status"], "pending")
                self.assertIn("IEC 61892", rows["C", key]["standard"])
        self.assertEqual(rows["C", "earth_ie"]["status"], "pass")
        self.assertIn("dokumentreferanse", rows["C", "earth_ie"]["detail"])

    def test_ex_motor_rejects_same_time_and_unmatched_locked_rotor_evidence(self):
        p = circuit(motor=True)
        motor = p["nodes"][-1]["data"]
        row = results(p)["L", "ex_te"]
        self.assertEqual((row["status"], row["margin_s"]), ("pass", .5))
        motor["ex_trip_s"] = 8
        self.assertEqual(results(p)["L", "ex_te"]["status"], "fail")
        motor.update(ex_trip_s=7.5, ex_trip_ia_in=6.4)
        self.assertEqual(results(p)["L", "ex_te"]["status"], "pending")
        motor.update(ex_trip_ia_in=6.5, ex_protection_id="Q-reserve")
        self.assertEqual(results(p)["L", "ex_te"]["status"], "pending")
        motor.update(ex_protection_id="Q", ex_trip_ref="")
        self.assertEqual(results(p)["L", "ex_te"]["status"], "pending")

    def test_ex_motor_declines_converter_or_inactive_feeder(self):
        p = circuit(motor=True)
        p["settings"].update(scenarios={"Stans": {"Q": "open"}}, scenario="Stans")
        self.assertFalse(any(row["key"] == "ex_te" and row["status"] == "pass" for row in evaluate(p)))
        for kind, reason in (("vfd", "Frekvensomformer"), ("inverter", "Vekselretter"), ("ups", "UPS")):
            with self.subTest(kind=kind):
                p = circuit(motor=True)
                insert_converter(p, kind, 400)
                rows = results(p)
                self.assertEqual(rows["V", "conversion"]["status"], "calculated")
                self.assertEqual(rows["L", "ex_te"]["status"], "pending")
                self.assertIn(reason, rows["L", "ex_te"]["detail"])

    def test_ex_motor_rejects_transformer_primary_side_protection(self):
        p = circuit(motor=True)
        insert_converter(p, "transformer", 230)
        rows = results(p)
        self.assertEqual(rows["V", "conversion"]["status"], "calculated")
        self.assertEqual(rows["L", "ex_te"]["status"], "pending")
        self.assertIn("sekundærside", rows["L", "ex_te"]["detail"])

        # Model a secondary-side device with matching evidence instead.
        p["edges"][0].update(source="S", target="V")
        p["edges"][1].update(source="Q", target="L")
        p["edges"][2].update(source="V", target="Q")
        p["nodes"][-2]["data"]["ex_trip_ref"] = "Prøvedata Q ved 230 V på sekundærsiden"
        self.assertEqual(results(p)["L", "ex_te"]["status"], "pass")
