"""Synthetic, metric ETIM xChange samples. No catalogue or manufacturer documents."""

from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import vern_etim
from vern_exchange import validate_device


def product(cls="EC000042", *, make="Eksempel", release="11.0", **features):
    rows = []
    for key, value in features.items():
        field = "EtimValueCode" if isinstance(value, str) and value.startswith("EV") else "EtimValueNumeric"
        rows.append({"EtimFeatureCode": key, field: value})
    return {
        "ProductIdentification": {"ManufacturerName": make, "ManufacturerProductNumber": "00016"},
        "EtimClassification": [{"EtimReleaseVersion": release, "EtimClassCode": cls, "EtimFeatures": rows}],
    }


def raw(*products, **extra):
    catalogue = dict(SchemaVersion="2.0", CatalogueType="FULL", CatalogueId="DEMO",
                     CatalogueValidityStart="2026-01-01", Language=["nb-NO"],
                     Supplier=[{"SupplierName": "Testleverandør", "Product": list(products)}])
    return json.dumps({**catalogue, **extra}).encode()


class EtimDraft(unittest.TestCase):
    def test_c16_is_a_draft_and_keeps_two_voltage_ratings_separate(self):
        row = product(EF000227="16", EF000889="EV000084", EF008618="2", EF005548="1",
                      EF000187="EV000460", EF027114="10", EF027115="6")
        row["EtimClassification"][0]["EtimClassVersion"] = 10
        row["ProductIdentification"]["ProductGtin"] = ["00000000000017"]
        output = vern_etim.draft(raw(row), "00016")
        self.assertEqual(output["status"], "DRAFT")
        self.assertEqual(output["profile"], {
            "kind": "breaker",
            "data": dict(manufacturer="Eksempel", order_code="00016", gtin="00000000000017",
                         etim_class="EC000042", etim_release="11.0", device_class="Automatsikring",
                         rating=16, characteristic="C", poles=2, operating_system="AC"),
        })
        self.assertEqual(output["review_only"], dict(protected_poles=1, icn_230v_ka=10, icn_400v_ka=6))
        for item in (output, output["profile"]):
            with self.assertRaises(ValueError):
                validate_device(item)

    def test_filter_by_identity_and_release_preserves_distinct_gtins(self):
        a = product(make="Annen")
        b = product(release="10.0", EF009556="4.5", EF009555="3", EF000187="EV000509")
        b["EtimClassification"].extend(product()["EtimClassification"])
        b["ProductIdentification"]["ProductGtin"] = ["00000000000017", "00000000000024"]
        for flags in ({}, {"manufacturer": "Eksempel"}, {"release": "11.0"}):
            with self.assertRaisesRegex(ValueError, "Flere treff"):
                vern_etim.draft(raw(a, b), "00016", **flags)
        out = vern_etim.draft(raw(a, b), "00016", manufacturer="Eksempel", release="10.0")
        self.assertNotIn("gtin", out["profile"]["data"])
        self.assertNotIn("operating_system", out["profile"]["data"])
        self.assertEqual(out["review_only"]["icn_230v_ka"], 4.5)
        self.assertEqual(out["review_only"]["icn_400v_ka"], 3)
        self.assertEqual(out["review_only"]["voltage_type"], "AC/DC")
        self.assertEqual(len(out["review_only"]["gtins"]), 2)
        with self.assertRaises(ValueError):
            vern_etim.draft(raw(a), "16")

    def test_residual_milliamperes_and_no_guessed_device_or_current(self):
        for cls, kind in (("EC000003", "rcd"), ("EC000905", "breaker")):
            out = vern_etim.draft(raw(product(cls, EF002358="0.03")), "00016")["profile"]
            self.assertEqual(out["kind"], kind)
            self.assertEqual(out["data"]["residual_ma"], 30)
            self.assertNotIn("rating", out["data"])
        row = product("EC003538", EF000001="4", EF000111="24", EF011925="5", EF011922="1.8")
        out = vern_etim.draft(raw(row), "00016")
        self.assertEqual(out["profile"]["data"]["rating"], 4)
        for field in ("dc_trip_points", "curve_points", "operating_system", "device_class"):
            self.assertNotIn(field, out["profile"]["data"])
        self.assertEqual(out["review_only"], dict(operating_v=24, switch_off_ms=5, current_limit_multiple=1.8))
        for cls in ("EC000074", "EC000228"):
            data = vern_etim.draft(raw(product(cls, EF001389="80", EF001391="3")), "00016")["profile"]["data"]
            self.assertEqual(data["poles"], 3)
            self.assertNotIn("rating", data)  # Iu does not establish the release rating.

    def test_rejects_conflicts_invalid_numbers_unsupported_and_oversized_input(self):
        duplicate = product(EF000227="16")
        features = duplicate["EtimClassification"][0]["EtimFeatures"]
        features.append(dict(features[0]))
        version = product()
        version["EtimClassification"][0]["EtimClassVersion"] = 9
        gtin = product()
        gtin["ProductIdentification"]["ProductGtin"] = ["00000000000018"]
        for sample in (raw(product("EC999999")), raw(product(release="DYNAMIC")), raw(version),
                       raw(product(), CatalogueType="CHANGE"), raw(product(), SchemaVersion="1.1"),
                       raw(duplicate), raw(gtin), raw(product(EF000227="NaN")), raw(product(EF000227=True)),
                       raw(product(EF008618="1", EF005548="2")), raw(product(EF008618="1.5")),
                       b'{"a":1,"a":2}', b'{"a":NaN}', b"[" * 1500 + b"]" * 1500):
            with self.assertRaises(ValueError):
                vern_etim.draft(sample, "00016")
        with patch.object(vern_etim, "MAX_BYTES", 10), self.assertRaises(ValueError):
            vern_etim.draft(raw(product()), "00016")

    def test_cli_no_overwrite_and_no_output_in_catalogue(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "etim.json"
            out = Path(folder) / "draft.json"
            source.write_bytes(raw(product()))
            args = [str(source), "--order-code", "00016", "-o"]
            vern_etim.main([*args, str(out)])
            self.assertEqual(json.loads(out.read_bytes())["status"], "DRAFT")
            devices = Path(folder) / "devices"
            devices.mkdir()
            for dest in (out, source, devices / "v-artikkel.json"):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    vern_etim.main([*args, str(dest)])
            self.assertEqual(source.read_bytes(), raw(product()))
            self.assertFalse(list(devices.iterdir()))
