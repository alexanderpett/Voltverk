"""Reference current, route changes, applicability and migration of actual project snapshots."""
from copy import deepcopy
from pathlib import Path
import unittest

from cable_catalog import GENERAL, GROUPS, standard_rows
from cable_method_e import CLEARANCE, LADDER, PERFORATED, SOLID, SPACED, TOUCHING
from cable_table import cable_network, larger_installations, select_installed_cable, source_row, update_cable_route
from engineering import evaluate
from project import load_project


class MethodE(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products = {row["name"]: row for row in standard_rows()}
        cls.route = dict(installation="E", cable_e_trays=1, cable_e_circuits=8, cable_e_spacing=TOUCHING,
                         cable_e_support=LADDER, cable_extra_factor=.7, ambient_temp=30)
        cls.network = dict(system="AC3", voltage=690, frequency=60, network_neutral="none")

    def rate(self, name="BFOU 3x95/50 0,6/1 kV", network=None, **changes):
        return select_installed_cable(dict(self.route, **changes), self.products[name], network or self.network)

    def test_reference_current_and_factors_follow_the_installed_circuit(self):
        self.assertAlmostEqual(self.rate()["iz"], 298 * .78 * .7)
        self.assertAlmostEqual(self.rate(ambient_temp=35)["iz"], 298 * .96 * .78 * .7)
        self.assertAlmostEqual(self.rate(ambient_temp=33)["iz"], 298 * .96 * .78 * .7)
        two = self.rate("BFOU 2x6/6 0,6/1 kV", phase="L1-L2", ambient_temp=35)
        self.assertAlmostEqual(two["iz"], 63 * .96 * .78 * .7)
        self.assertEqual(two["cable_product"]["ampacity"], 44)
        self.assertIn("52B-12", two["ampacity_ref"])
        self.assertIn("Gruppefaktor 0.78", two["cable_basis"]["conditions"])
        repeat = select_installed_cable(two, two["cable_product"], self.network)
        self.assertEqual(two, repeat)
        self.assertGreater(larger_installations(two, self.network)[0]["iz"], two["iz"])
        self.assertEqual(self.rate(cable_extra_factor=1, cable_e_circuits=1)["iz"], 298)

    def test_group_geometry_uses_specific_support_and_spacing(self):
        for support, spacing, n, trays, expected in (
            (LADDER, TOUCHING, 8, 1, .78), (PERFORATED, TOUCHING, 8, 1, .73),
            (SOLID, TOUCHING, 3, 2, .76), (PERFORATED, SPACED, 5, 2, .87),
            (LADDER, SPACED, 3, 2, .98), (LADDER, TOUCHING, 6, 4, .68),
        ):
            with self.subTest(support=support, spacing=spacing, n=n, trays=trays):
                result = self.rate(cable_e_support=support, cable_e_spacing=spacing, cable_e_circuits=n,
                                   cable_e_trays=trays, cable_e_clearance=CLEARANCE, cable_extra_factor=1)
                self.assertAlmostEqual(result["iz"], 298 * expected)
        for overrides in (dict(cable_e_trays=2), dict(cable_e_spacing="Med avstand"),
                          dict(cable_e_spacing=SPACED, cable_e_clearance=CLEARANCE, cable_e_circuits=7),
                          dict(cable_e_trays=1.5), dict(cable_e_support=""), dict(ambient_temp=81)):
            with self.subTest(changes=overrides):
                result = self.rate(**overrides)
                self.assertNotIn("iz", result)
                self.assertTrue(result["cable_basis"]["rating_reason"])

    def test_product_and_number_of_loaded_conductors_are_checked(self):
        for name, network in (("BFOU 1x95/10 0,6/1 kV", self.network),
                              ("BFOU 2x6/6 0,6/1 kV", self.network),
                              ("BFOU 3x95/50 0,6/1 kV", dict(self.network, system="DC")),
                              ("BFOU 3x95/50 0,6/1 kV", dict(self.network, frequency=400)),
                              ("BFOU 3x95/50 0,6/1 kV", dict(self.network, voltage=3300)),
                              ("BFOU 3x95/50 0,6/1 kV", dict(self.network, voltage=None))):
            with self.subTest(product=name, network=network):
                self.assertNotIn("iz", self.rate(name, network))
        raw = self.products["BFOU 3x95/50 0,6/1 kV"]
        for altered in (dict(material="Al"), dict(voltage="6/10 kV"), dict(conductor_limit=70),
                        dict(reference="Ukjent konstruksjon")):
            with self.subTest(altered=altered):
                self.assertNotIn("iz", select_installed_cable(self.route, dict(raw, **altered), self.network))

    def test_signal_cables_stay_out_of_the_power_network_when_rating_is_unavailable(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        project = load_project(path)
        for usage in ("instrument", "data"):
            product = next(row for row in self.products.values() if row["usage"] == usage)
            for route in (dict(ambient_temp=89), dict(ambient_temp=90), dict(self.route, ambient_temp=90)):
                with self.subTest(usage=usage, route=route):
                    data = select_installed_cable(route, product, self.network)
                    self.assertEqual(data["cable_basis"]["usage"], usage)
                    self.assertNotIn("iz", data)
                    project["edges"][-1]["data"] = data
                    rows = [r for r in evaluate(project) if r["id"] == "W1"]
                    self.assertEqual([(r["key"], r["status"]) for r in rows], [("connection", "skipped")])

    def test_legacy_catalogue_match_cannot_override_conflicting_product_data(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        for key, value, cached in (("conductor_limit", 70, False), ("material", "Al", False),
                                   ("voltage", "6/10 kV", False), ("cores", 3, False),
                                   ("equal_working_cores", 1, True), ("material", "Al", True)):
            with self.subTest(key=key, cached=cached):
                project = load_project(path)
                edge = project["edges"][-1]
                data = edge["data"]
                if cached:
                    data = edge["data"] = select_installed_cable(
                        data, data["cable_product"], cable_network(project, edge))
                    self.assertAlmostEqual(data["iz"], 36 * .96 * .78 * .7)
                del data["cable_product"]
                data["cable_basis"][key] = value
                before = deepcopy(project)
                row = next(r for r in evaluate(project) if r["id"] == "W1" and r["key"] == "ampacity")
                self.assertEqual(row["status"], "pending")
                self.assertIsNone(row.get("limit"))
                self.assertEqual(source_row(data)[key], value)
                self.assertEqual(project, before)

    def test_switch_from_legacy_e_to_b4_never_reuses_installed_table_current(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        for field, value, expected in (("conductor_limit", "90", 26), ("cores", "2,0", 26),
                                       ("material", "Al", None), ("conductor_limit", 70, None)):
            with self.subTest(field=field, value=value):
                project = load_project(path)
                project["nodes"][-1]["data"]["kw"] = 6.9  # 30 A at 230 V
                edge = project["edges"][-1]
                data = edge["data"] = select_installed_cable(
                    edge["data"], edge["data"]["cable_product"], cable_network(project, edge))
                self.assertEqual(data["cable_basis"]["ampacity"], 36)
                data.pop("cable_product")
                data["cable_basis"][field] = value
                route = dict(installation=GENERAL, cable_grouping=GROUPS[0], ambient_temp=45, cable_extra_factor=1)
                edge["data"] = update_cable_route(project, edge, data, dict(data, **route), set(route))
                row = next(r for r in evaluate(project) if r["id"] == "W1" and r["key"] == "ampacity")
                self.assertEqual(row.get("limit"), expected)
                self.assertEqual(row["status"], "fail" if expected else "pending")

    def test_opening_older_project_recalculates_at_current_route_without_mutating_file(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "Febdok-referanse-230V-IT.voltverk"
        for basis_only in (True, False):
            with self.subTest(basis_only=basis_only):
                project = load_project(path)
                edge = project["edges"][-1]["data"]
                if basis_only:
                    del edge["cable_product"]
                    for key in ("cable_e_trays", "cable_e_circuits", "cable_e_spacing", "cable_e_support", "cable_extra_factor"):
                        edge["cable_basis"][key] = edge.pop(key)
                before = deepcopy(project)
                def evaluated():
                    row = next(r for r in evaluate(project) if r["id"] == "W1" and r["key"] == "ampacity")
                    return row.get("limit")
                self.assertAlmostEqual(evaluated(), 36 * .96 * .78 * .7)
                self.assertEqual(project, before)
                edge["ambient_temp"] = 45
                self.assertAlmostEqual(evaluated(), 36 * .87 * .78 * .7)
                edge["cable_e_trays"] = 2
                self.assertIsNone(evaluated())
