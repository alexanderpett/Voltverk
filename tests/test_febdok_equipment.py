"""Synthetic installed equipment for FDWB reconciliation and data separation."""
import unittest
from unittest.mock import patch

from engine import protection_current
from febdok_equipment import equipment_data, inspect_equipment


def cable(uid, product=None, **fields):
    return dict(type="CircuitCable", guid=uid, reference=uid, description="", fields=fields, product=product or {})


def device(uid, product=None, **fields):
    return dict(type="CircuitProtectiveDevice", guid=uid, reference="", description="", fields=fields, product=product or {})


def catalog_device():
    return dict(id="T-C10", kind="breaker", name="TC10", data=dict(
        manufacturer="Test", model="TC10", rating=10, poles=2, order_code="T-10", gtin="TEST-GTIN",
        device_class="Automatsikring", characteristic="C"))


PRODUCT = dict(Guid="PRODUCT", LastModified="2030-01", Manufacturer="Test", **{
    "BreakerClass": "MCB", "TrippingCurveDesignation": "C", "RatedInProtection": "10",
    "ArtNo2p": "T-10", "EanNo2p": "TEST-GTIN", "BreakerUnit/Type": "TC10"})
CABLE = dict(Guid="WIRE", LastModified="2030-02", Manufacturer="Test", CableId="EPR 3x6", CableType="EPR",
             LineConductorCsa="6", PEConductorCsa="4", MaxOperationalTemperature="85", ArticleNumber="K100")


def inspect(*components, profiles=None, cables=None):
    receiver = dict(type="CircuitFixedLoad", guid="END", reference="L3", description="Varmepunkt", fields={}, product={})
    study = dict(root=dict(guid="B", reference="Testtavle"),
                 circuits=[dict(guid="CUR", owner_guid="B", index=0, reference="01", elements=[*components, receiver])])
    with patch("febdok_equipment.standard_rows", return_value=cables or []), \
         patch("febdok_equipment.read_company", return_value=[]), \
         patch("febdok_equipment.available_profiles", return_value=profiles or []):
        return inspect_equipment(study)


class EquipmentTests(unittest.TestCase):
    def test_exact_sku_and_gtin_required_to_agree(self):
        selected = device("Q", PRODUCT, PoleUsage="Pole_2p")
        row = catalog_device()
        review = inspect(selected, profiles=[row])
        self.assertEqual(review.items[0]["status"], "catalog")
        self.assertEqual(equipment_data(selected, {}, review)["equipment_profile_id"], row["id"])
        for change in (dict(GtinNumber="wrong"), dict(ManufacturerArticleNumber="other")):
            c = device("Q", PRODUCT, PoleUsage="Pole_2p", **change)
            self.assertEqual(inspect(c, profiles=[row]).items[0]["status"], "source")
        other = dict(row, id="ANOTHER")
        self.assertEqual(inspect(selected, profiles=[row, other]).items[0]["status"], "source")

    def test_cannot_match_neutral_or_a_different_rating_by_number_alone(self):
        row = catalog_device()
        for pole, rating in [("Pole_1pN", "10"), ("Pole_3p", "10"), ("Pole_2p", "16")]:
            p = dict(PRODUCT, RatedInProtection=rating)
            c = device("Q", p, PoleUsage=pole, ManufacturerArticleNumber="T-10")
            self.assertEqual(inspect(c, profiles=[row]).items[0]["status"], "source")

        rcbo = dict(PRODUCT, TrippingClass="RCBO", InRCD="300")
        for product in (rcbo, dict(PRODUCT, BreakerClass="MCCB")):
            with self.subTest(product=product):
                c = device("Q", product, PoleUsage="Pole_2p")
                self.assertEqual(inspect(c, profiles=[row]).items[0]["status"], "source")

        row["data"].update(device_class="Jordfeilautomat", residual_ma=30)
        for threshold, status in (("300", "source"), ("30.0", "catalog")):
            with self.subTest(threshold=threshold):
                c = device("Q", dict(rcbo, InRCD=threshold), PoleUsage="Pole_2p")
                review = inspect(c, profiles=[row])
                self.assertEqual(review.items[0]["status"], status)
                self.assertEqual(equipment_data(c, {}, review)["residual_ma"], float(threshold))

    def test_missing_product_does_not_invent_electrical_data(self):
        c = cable("C", Length="0", CurrentCarryingCapacity="0")
        q = device("Q", PoleUsage="Unknown", **{"NormalSettings/ThermalSetValue":"1"})
        review = inspect(c, q)
        self.assertTrue(all(i["status"] == "missing" and not i["group"] for i in review.items))
        self.assertIn("Varmepunkt", review.items[0]["source_fields"]["Mottaker"])
        self.assertIn("0", review.items[0]["source_fields"].values())
        data = equipment_data(c, {}, review)
        self.assertNotIn("length", data)
        self.assertNotIn("iz", data)
        self.assertIsNone(protection_current(equipment_data(q, {}, review)))

    def test_keep_product_geometry_route_and_source_values_separate(self):
        c = cable("C", CABLE, Length="45", CurrentCarryingCapacity="17", ActualConductorTemperature="44",
                  **{"LayingConfiguration/AmbientTemperature":"35", "LayingConfiguration/WiringCode1":"E"})
        review = inspect(c)
        data = equipment_data(c, {}, review)
        self.assertEqual((data["area"], data["pe_area"], data["length"], data["ambient_temp"]), (6, 4, 45, 35))
        self.assertEqual(data["cable_basis"]["conductor_limit"], 85)
        self.assertNotIn("iz", data)
        self.assertEqual(data["febdok_equipment"]["fields"]["CurrentCarryingCapacity"], "17")

    def test_assignment_from_export_never_copies_donor_installation(self):
        donor = device("D", PRODUCT, PoleUsage="Pole_2p", ManufacturerArticleNumber="donor-code")
        empty = device("Q", PoleUsage="Unknown", OperationalVoltage="690")
        other = device("P", PoleUsage="Pole_3p")
        review = inspect(donor, empty, other)
        choice = review.by_guid["D"]["group"]
        data = equipment_data(empty, {"Q":choice}, review)
        self.assertEqual(data["rating"], 10)
        self.assertNotIn("poles", data)
        self.assertNotIn("order_code", data)
        self.assertEqual(data["febdok_equipment"]["fields"]["OperationalVoltage"], "690")
        with self.assertRaisesRegex(ValueError, "polbruk"):
            equipment_data(other, {"P":choice}, review)

    def test_profile_selected_in_cable_menu_is_a_native_product(self):
        c = cable("C", Length="18")
        row = dict(name="Test A", manufacturer="Test", family="XL", usage="unrated", area=10,
                   conditions="Dokumentert geometri", reference="Testark", conductor_limit=80)
        review = inspect(c, cables=[row])
        key, _ = review.choices("cable")[0]
        data = equipment_data(c, {"C": key}, review)
        self.assertEqual(data["cable_product"]["name"], "Test A")
        self.assertEqual(data["cable_basis"]["name"], "Test A")
        self.assertEqual((data["area"], data["length"]), (10, 18))
        self.assertNotIn("iz", data)

    def test_adjustable_settings_are_not_project_confirmations(self):
        c = device("Q", dict(PRODUCT, BreakerClass="MCCB"), PoleUsage="Pole_2p",
                   **{"NormalSettings/ThermalSetValue": "0.8", "NormalSettings/ThermalSettingStatus": "InRange"})
        row = catalog_device()
        row["data"].update(adjustable_ir=True, ir_a=8)
        review = inspect(c, profiles=[row])
        self.assertIsNone(protection_current(equipment_data(c, {}, review)))
        manual = equipment_data(c, {"Q":review.choices("breaker")[-1][0]}, review)
        self.assertIsNone(protection_current(manual))

    def test_rcd_with_manual_identity_retains_own_threshold(self):
        c = dict(device("FI", RatedResidualReleaseCurrent="30", RcdType="TypeA"), type="CircuitRCD")
        review = inspect(c, profiles=[catalog_device()])
        self.assertEqual((review.items[0]["status"], review.items[0]["kind"]), ("missing", "rcd"))
        manual = dict(manufacturer="Test", model="FI", reference="ID-kort")
        data = equipment_data(c, {"FI":manual}, review)
        self.assertEqual((data["rcd_type"], data["residual_ma"], data["febdok_equipment"]["selection"]), ("A",30,manual))
        with self.assertRaises(ValueError):
            equipment_data(c, {"FI":"device:T-C10"}, review)
        with self.assertRaises(ValueError):
            equipment_data(c, {"FI":dict(manual, model="")}, review)
