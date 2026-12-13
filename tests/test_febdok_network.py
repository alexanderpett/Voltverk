"""Synthetic regressions for transactional network import and engineering field semantics."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from febdok_network import already_imported, build_project
from editor_actions import graph_fragment, paste_fragment
from project import example_project, load_project, save_project


def obj(guid, typ, reference="", product=None, **fields):
    return dict(guid=guid, type=typ, reference=reference, description="", fields=fields, product=product or {})


def circuit(guid, ref, parent, elements, index=0, **fields):
    row = obj(guid, "Circuit", ref, **fields)
    return dict(row, owner_guid=parent, elements=elements, index=index)


def study():
    root = obj("START", "StartDistributionBoard", "Forsøkstavle", Un="400", Ib="32",
               LiveConductorArrangement="L1_L2_L3_N", EarthingArrangement="TN_S",
               AmbientTemperature="-10", DistributionBoardOperation="Skilled", DesignBasis="NEK400_2022")
    feeder = circuit("MAIN", "0", "START", [
        obj("BREAKER", "CircuitProtectiveDevice"), obj("C1", "CircuitCable", Length="17"),
        obj("JB", "JunctionBox", "Boks")])
    fixed = circuit("OUT", "", "JB", [obj("C2", "CircuitCable"), obj("END", "CircuitDistributedLoad",
                    NoOfLoads="4", Pn="1.25", CosPhi="0.9", LiveConductorArrangement="L3_N")])
    supply = {"SystemVoltage": "400", "LiveConductorArrangement": "L1_L2_L3_N",
              "SystemEarthingArrangement": "TN_S", "SystemFrequency": "50", "DataDefined": "true",
              "Ik3pMax": "12", "Ik2pMin": "7.5", "CosphiIk3pMax": "0.4"}
    return dict(root=root, circuits=[feeder, fixed], network=supply, version="Test")


class FebdokDrawing(unittest.TestCase):
    def test_stale_saved_id_is_recovered_and_invalid_clip_is_atomic(self):
        source = build_project(study())
        original = source["settings"]["febdok_imports"]["START"]
        original["root_id"] = "old-id"
        fragment = graph_fragment(source, [("node", n["id"]) for n in source["nodes"]])
        entry = fragment["febdok_imports"]["START"]
        self.assertEqual(entry["root_id"], "FD-START")
        self.assertEqual(original["root_id"], "old-id")
        entry["circuits"] = []
        target = example_project()
        with self.assertRaises(ValueError):
            paste_fragment(target, fragment)
        self.assertEqual(target, example_project())

    def test_clipboard_limits_archives_to_whole_selected_imports(self):
        source = build_project(study(), existing=example_project(), attach_to="T1")
        other = study()
        other["root"]["guid"] = "OTHER"
        other["circuits"][0]["owner_guid"] = "OTHER"
        other["criteria"] = {"private": "unselected"}
        source = build_project(other, existing=source)
        before = deepcopy(source)
        selected = [("node", n["id"]) for n in source["nodes"] if n.get("febdok_root_guid") == "START"]
        self.assertNotIn("febdok_imports", graph_fragment(source, selected[:1]))
        fragment = graph_fragment(source, selected)
        self.assertEqual(set(fragment["febdok_imports"]), {"START"})
        self.assertNotIn("unselected", str(fragment))
        self.assertIsNone(fragment["febdok_imports"]["START"]["connected_to"])
        target = example_project()  # Same local T1 ID as the omitted board.
        paste_fragment(target, fragment)
        entry = target["settings"]["febdok_imports"]["START"]
        root = next(n["id"] for n in target["nodes"] if n.get("febdok_guid") == "START")
        self.assertEqual(entry, dict(before["settings"]["febdok_imports"]["START"],
                                     root_id=root, connected_to=None))
        entry["circuits"]["MAIN"]["fields"]["Un"] = "690"
        self.assertNotIn("Un", fragment["febdok_imports"]["START"]["circuits"]["MAIN"]["fields"])
        self.assertEqual(source, before)

    def test_full_ordered_connectivity_and_real_cable_identity(self):
        src = study()
        src["criteria"] = {"VoltageDropWarningLevelTotal": "6", "VoltageDropWarningLevelDistributor": "4"}
        original = deepcopy(src)
        project = build_project(src)
        self.assertEqual(src, original)
        objects = {n.get("febdok_guid"): n for n in project["nodes"]}
        by_id = {n["id"]: n.get("febdok_guid", "SUPPLY") for n in project["nodes"]}
        path = [(by_id[e["source"]], by_id[e["target"]], e["data"]["kind"], e.get("febdok_guid"))
                for e in project["edges"]]
        self.assertEqual(path, [
            ("SUPPLY", "START", "wire", None), ("START", "BREAKER", "wire", None),
            ("BREAKER", "JB", "cable", "C1"), ("JB", "END", "cable", "C2")])
        self.assertEqual(objects["START"]["data"]["board_temperature_c"], -10)
        self.assertNotIn("existing_a", objects["START"]["data"])
        self.assertNotIn("drop_limit", objects["START"]["data"])
        self.assertTrue(any("til belastning 6 %" in note for note in project["settings"]["import_notes"]))
        self.assertEqual(objects["END"]["data"]["kw"], 5.0)
        self.assertEqual(objects["END"]["data"]["phase"], "L3-N")
        self.assertEqual(objects["END"]["febdok_fields"]["NoOfLoads"], "4")
        self.assertEqual(objects["BREAKER"]["data"]["state"], "unknown")
        self.assertEqual(objects[None]["data"]["source_studies"]["3P"]["max"],
                         {"mode": "ik", "pf": 0.4, "ik": 12.0})
        self.assertEqual(objects[None]["data"]["source_studies"]["LL"]["min"]["ik"], 7.5)
        self.assertEqual(objects[None]["data"]["source_studies"]["LL"]["max"], {"mode": "ik"})
        self.assertNotIn("ac_r_min", objects[None]["data"])
        routes = project["settings"]["febdok_imports"]["START"]["circuits"]
        self.assertEqual(routes["OUT"]["reference"], "")
        self.assertEqual(routes["OUT"]["owner_guid"], "JB")
        self.assertTrue(any("FD-C1" in note for note in project["settings"]["import_notes"]))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Import.voltverk"
            save_project(project, path)
            self.assertEqual(load_project(path), project)

    def test_existing_board_is_untouched_and_collision_resolved(self):
        original = example_project()
        original["nodes"][1]["id"] = "FD-END"
        original["edges"][0]["target"] = "FD-END"
        before = deepcopy(original)
        src = study()
        project = build_project(src, existing=original, attach_to="T1")
        self.assertEqual(original, before)
        self.assertEqual(project["nodes"][:3], original["nodes"])
        self.assertEqual(project["edges"][:1], original["edges"])
        self.assertTrue(all(n["x"] > max(x["x"] for x in original["nodes"]) for n in project["nodes"][3:]))
        self.assertEqual(project["nodes"][-1]["id"], "FD-END-2")
        self.assertEqual(project["edges"][-1]["source"], "T1")
        self.assertEqual(project["edges"][-1]["target"], "FD-START")
        self.assertEqual(project["edges"][-1]["data"]["kind"], "wire")
        self.assertFalse(any(n["kind"] == "source" for n in project["nodes"]))
        self.assertEqual(project["settings"]["febdok_imports"]["START"]["network"], src["network"])
        project["nodes"][-1]["name"] = "Lokalt navn"
        self.assertTrue(already_imported(project, src))
        snapshot = deepcopy(project)
        with self.assertRaisesRegex(ValueError, "allerede"):
            build_project(src, existing=project)
        self.assertEqual(project, snapshot)
        separate = build_project(src, existing=original)
        old_ids = {n["id"] for n in original["nodes"]}
        self.assertFalse(any(e["source"] in old_ids or e["target"] in old_ids for e in separate["edges"][1:]))

    def test_incompatible_attachment_and_late_invalid_choice_are_atomic(self):
        existing = example_project()
        existing["nodes"][0]["data"]["voltage"] = 690
        before = deepcopy(existing)
        with self.assertRaisesRegex(ValueError, "spenning"):
            build_project(study(), existing=existing, attach_to="T1")
        with self.assertRaisesRegex(ValueError, "fordeling"):
            build_project(study(), existing=existing, attach_to="Q1")
        with self.assertRaisesRegex(ValueError, "katalog"):
            build_project(study(), {"C2": "invalid"}, existing=existing)
        self.assertEqual(existing, before)

    def test_cable_joints_and_empty_circuits_preserve_each_branch(self):
        src = study()
        src["circuits"] = [
            circuit("R1", "1", "START", [obj("C1", "CircuitCable"), obj("C2", "CircuitCable")]),
            circuit("R2", "", "START", [], 1)]
        p = build_project(src)
        self.assertEqual([e.get("febdok_guid") for e in p["edges"] if e["data"]["kind"] == "cable"], ["C1", "C2"])
        self.assertEqual(len(p["nodes"]), len({(n["x"], n["y"]) for n in p["nodes"]}))
        self.assertEqual({e.get("febdok_circuit_guid") for e in p["edges"]}, {"", "R1", "R2"})

    def test_unknown_equipment_is_not_bridged_by_a_wire(self):
        src = study()
        src["circuits"].append(circuit("R3", "B-12", "START", [obj("NEW", "NewFebdokEquipment")], 2))
        existing = example_project()
        before = deepcopy(existing)
        with self.assertRaisesRegex(ValueError, "NewFebdokEquipment på kurs B-12"):
            build_project(src, existing=existing)
        self.assertEqual(existing, before)

    def test_motor_shaft_power_transformer_direction_and_unknown_values(self):
        src = study()
        plate = dict(RatedVoltagePrimary="400", RatedVoltageSecondary="230",
                     ShortCircuitVoltageR="0", ShortCircuitVoltageX="4", RatedTotalPower="80")
        src["circuits"] = [
            circuit("R", "M", "START", [
                obj("TR", "CircuitTransformer", product=plate, PrimaryWindingDowstream="true"),
                obj("M", "CircuitMotorLoad", Pn="8", Efficiency="0.8",
                    LiveConductorArrangement="L1_L2_L3")], LiveConductorArrangement="L1_L2_L3"),
            circuit("R2", "2", "START", [obj("U", "CircuitMotorLoad", Pn="10", Efficiency="0")], 1)]
        p = build_project(src)
        data = {n.get("febdok_guid"): n["data"] for n in p["nodes"]}
        self.assertEqual((data["TR"]["voltage"], data["TR"]["output_voltage"]), (230, 400))
        self.assertEqual(data["TR"]["transformer_uk_pct"], 4)
        self.assertEqual(data["TR"]["output_system"], "AC3")
        self.assertEqual(data["M"]["kw"], 10)
        self.assertNotIn("kw", data["U"])
