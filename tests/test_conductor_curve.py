from pathlib import Path
import unittest

from project import load_project
from protection_study import conductor_limits, study_context


class ConductorLimits(unittest.TestCase):
    def test_each_conductor_has_its_own_current_area_material_and_reference(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Selektivitet.voltverk"
        model = load_project(path)
        limits = study_context(model, ("node", "Q3"))["conductor_limits"]
        self.assertEqual([c["label"] for c in limits], ["Fase · W3", "PE · W3"])
        self.assertEqual([c["ks_a_sqrt_s"] for c in limits], [143 * 300, 143 * 150])
        self.assertFalse(study_context(model, ("node", "Q1"))["conductor_limits"])
        w3 = next(e for e in model["edges"] if e["id"] == "W3")
        w3["data"]["pe_thermal_ref"] = " "
        self.assertEqual([c["role"] for c in conductor_limits([w3])], ["phase"])
        w3["data"].update(pe_thermal_ref="Øvingsdata", earth_roles="IE, IS", adiabatic_k=float("inf"))
        self.assertEqual(conductor_limits([w3]), [])
