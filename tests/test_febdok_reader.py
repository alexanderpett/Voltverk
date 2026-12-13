"""Synthetic FDWB exports exercise structural integrity, missing products and revisions."""
from copy import deepcopy
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from febdok_network import build_project
from febdok_reader import read_fdwb


def xml_group(element, **fields):
    for name, value in fields.items():
        ET.SubElement(element, name).text = value
    return element


def append_circuit(owner, guid, index):
    return xml_group(ET.SubElement(owner.find("DbCircuits"), "Circuit"), Guid=guid, Index=str(index))


def append_element(circuit, tag, guid, index, **fields):
    wrapper = xml_group(ET.SubElement(circuit, "CircuitElement"), Index=str(index), ElementType=tag)
    return xml_group(ET.SubElement(wrapper, tag), Guid=guid, **fields)


def export():
    plant = ET.Element("Plant")
    meta = xml_group(ET.SubElement(plant, "PlantMetaData"), Guid="study", FebDokVersion="8.example")
    xml_group(meta, LastModifiedBy="Private metadata")
    xml_group(ET.SubElement(plant, "PlantDesignCriteriaData"), VoltageDropWarningLevelTotal="7.2",
              VoltageDropWarningLevelDistributor="3", NotStudyData="Private metadata")
    root = xml_group(ET.SubElement(plant, "StartDistributionBoard"), Guid="start", Un="690",
                     ReferenceDesignation="SYN-A")
    ET.SubElement(root, "DbCircuits")
    # The export has explicit local indexes. Name-less circuits remain distinct.
    append_circuit(root, "c2", 1)
    c1 = append_circuit(root, "c1", 0)
    board = append_element(c1, "DistributionBoard", "sub", 1)
    cable = append_element(c1, "CircuitCable", "w1", 0, CableApplied="p",
                           CableAppliedLastModified="b", Length="21", CreatedBy="Private metadata")
    xml_group(ET.SubElement(cable, "LayingConfiguration"), AmbientTemperature="35")
    ET.SubElement(board, "DbCircuits")
    c3 = append_circuit(board, "c3", 0)
    append_element(c3, "CircuitCable", "w2", 0, CableApplied="p", CableAppliedLastModified="unavailable")
    register = ET.SubElement(plant, "CableInPlant")
    for revision, size in (("a", "10"), ("b", "16")):
        xml_group(ET.SubElement(ET.SubElement(register, "CableApplied"), "CableUsed"),
                  Guid="p", LastModified=revision, LineConductorCsa=size, Rpos="2.81", Originator="Private metadata")
    return xml_group(plant, TotalNumberOfDistributors="2", TotalNumberOfCircuits="3")


def fdwb(xml):
    return "FebDok test".encode("utf-16-le") + gzip.compress(xml)


class TestFebdokReader(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "synthetic.fdwb"

    def read(self, plant):
        self.path.write_bytes(fdwb(ET.tostring(plant, encoding="utf-8")))
        return read_fdwb(self.path)

    def test_topology_and_product_revisions(self):
        study = self.read(export())
        self.assertEqual(study["root"]["guid"], "start")
        self.assertEqual(study["plant_guid"], "study")
        self.assertEqual(study["version"], "8.example")
        self.assertEqual(study["criteria"], {"VoltageDropWarningLevelTotal": "7.2",
                                             "VoltageDropWarningLevelDistributor": "3"})
        self.assertEqual([(c["guid"], c["owner_guid"]) for c in study["circuits"]],
                         [("c1", "start"), ("c3", "sub"), ("c2", "start")])
        cable, board = study["circuits"][0]["elements"]
        self.assertEqual((cable["guid"], board["guid"]), ("w1", "sub"))
        self.assertEqual(cable["product"]["LineConductorCsa"], "16")
        self.assertEqual(cable["fields"]["LayingConfiguration/AmbientTemperature"], "35")
        self.assertEqual(cable["product"]["Rpos"], "2.81")
        self.assertFalse(study["circuits"][1]["elements"][0]["product"])
        self.assertEqual(study["counts"]["unique_guids"], 7)
        self.assertNotIn("Private metadata", str(study))

        for field, direction, expected in (("PrimaryWindingDownstream", "false", (690, 230)),
                                           ("PrimaryWindingDowstream", "true", (230, 690))):
            with self.subTest(field=field):
                plant = export()
                route = plant.find("StartDistributionBoard/DbCircuits/Circuit")
                append_element(route, "CircuitTransformer", "tr", 0, TransformerApplied="plate",
                               **{field: direction})
                registry = ET.SubElement(plant, "TransformersInPlant")
                plate = ET.SubElement(ET.SubElement(registry, "TransformerApplied"), "UserTransformer")
                xml_group(plate, TransformerGUID="plate", RatedVoltagePrimary="690", RatedVoltageSecondary="230")
                project = build_project(self.read(plant))
                data = next(n["data"] for n in project["nodes"] if n.get("febdok_guid") == "tr")
                self.assertEqual((data.get("voltage"), data.get("output_voltage")), expected)

    def test_ambiguous_product_is_unresolved(self):
        plant = export()
        register = plant.find("CableInPlant")
        extra = deepcopy(register[-1])
        extra.find("CableUsed/LineConductorCsa").text = "25"
        register.append(extra)
        study = self.read(plant)
        self.assertFalse(study["circuits"][0]["elements"][0]["product"])

    def test_invalid_topology_fails_before_returning_a_partial_study(self):
        plant = export()
        route = plant.find("StartDistributionBoard/DbCircuits/Circuit")
        append_element(route, "CircuitTransformer", "tr", 0, PrimaryWindingDownstream="true",
                       PrimaryWindingDowstream="false")
        with self.assertRaisesRegex(ValueError, "viklingsretning"):
            self.read(plant)

        for path, value in (("TotalNumberOfDistributors", "5"), ("TotalNumberOfCircuits", "8"),
                            (".//DistributionBoard/Guid", "start"), (".//Circuit/Index", "11"),
                            (".//CircuitElement/ElementType", "BadTag")):
            with self.subTest(path=path):
                plant = export()
                plant.find(path).text = value
                with self.assertRaises(ValueError):
                    self.read(plant)

    def test_invalid_envelopes(self):
        original = fdwb(ET.tostring(export()))
        for invalid in (b"", b"junk", original[:-1], original + gzip.compress(b"x"),
                        fdwb(b"<Plant>"), fdwb(b"<Other/>"),
                        fdwb(b"<!DOCTYPE Plant><Plant/>")):
            with self.subTest(size=len(invalid)):
                self.path.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    read_fdwb(self.path)


if __name__ == "__main__":
    unittest.main()
