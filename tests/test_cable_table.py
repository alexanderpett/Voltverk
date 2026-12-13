from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cable_table import apply_profile, normalized, read_rows, write_rows


class CableLibrary(unittest.TestCase):
    def setUp(self):
        self.row = {
            "name": "Test ; Cu",
            "area": 6,
            "ampacity": "30,5",
            "factor": "0,8",
            "reference": "Syntetisk test, rev. A, rad 9",
            "conditions": "Referansetest",
            "material": "Cu",
            "x_ohm_km": 0,
        }

    def test_traceable_immutable_application(self):
        old = {
            "kind": "wire",
            "time": 0.5,
            "length": 75,
            "rho": 0.02,
            "dc_rho_max": 0.025,
            "x_ohm_km": 0.2,
            "ac_r_cold": 0.5,
            "ac_r_hot": 0.9,
            "ac_cable_ref": "Gammel kabel",
            "time_ref": "Gammel vernanalyse",
            "time_limit": 0.6,
            "cable_basis": {"name": "Gammel"},
        }
        original = deepcopy(old)
        applied = apply_profile(old, self.row)
        self.assertEqual(old, original)
        self.assertEqual(applied["kind"], "cable")
        self.assertEqual(applied["length"], 75)
        for key in ("time", "time_ref", "ac_r_cold", "ac_r_hot", "ac_cable_ref"):
            self.assertNotIn(key, applied)
        self.assertEqual(applied["time_limit"], 0.6)
        self.assertEqual(applied["area"], 6)
        self.assertAlmostEqual(applied["iz"], 24.4)
        self.assertEqual(applied["cable_basis"], normalized(self.row))
        self.assertNotIn("rho", applied)
        self.assertNotIn("dc_rho_max", applied)
        self.assertEqual(applied["x_ohm_km"], 0)

    def test_identical_selection_preserves_later_qualified_fault_data(self):
        data = apply_profile({}, self.row)
        data.update(mesh_op_r_km=0.6, ac_r_hot=0.7, time=0.2, time_ref="Ny dokumentasjon", ac_cable_ref="Ny tabell")
        self.assertEqual(apply_profile(data, self.row), data)
        changed = apply_profile(data, dict(self.row, area=10))
        for key in ("mesh_op_r_km", "ac_r_hot", "time", "time_ref", "ac_cable_ref"):
            self.assertNotIn(key, changed)

    def test_invalid_profile_never_produces_a_rating(self):
        for key, value in [
            ("area", 0),
            ("ampacity", "inf"),
            ("factor", "abc"),
            ("factor", 0),
            ("rho", 0),
            ("conditions", " "),
            ("reference", ""),
            ("x_ohm_km", -1),
            ("dc_rho_max", float("nan")),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                apply_profile({}, dict(self.row, **{key: value}))

    def test_csv_round_trip_preserves_decimal_commas_and_quoted_text(self):
        with TemporaryDirectory() as folder:
            file = Path(folder) / "Kabeltabell.csv"
            write_rows(file, [self.row])
            self.assertEqual(read_rows(file), [normalized(self.row)])
            self.assertTrue(file.read_bytes().startswith(b"\xef\xbb\xbf"))
            file.write_text(
                'name;area;ampacity;factor;reference;conditions\n"Kabel; X";6;30,5;0,8;A;B\n',
                encoding="utf-8",
            )
            self.assertAlmostEqual(read_rows(file)[0]["ampacity"], 30.5)
            write_rows(file, [])
            self.assertEqual(read_rows(file), [])

    def test_batch_import_is_atomic_and_reports_line_number(self):
        with TemporaryDirectory() as folder:
            file = Path(folder) / "Bad.csv"
            file.write_text(
                "name;area;ampacity;factor;reference;conditions\n"
                "Rad 1;4;30;1;Test;A\nRad 2;-6;40;1;Test;A\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Linje 3"):
                read_rows(file)
            old_bytes = file.read_bytes()
            with self.assertRaises(ValueError):
                write_rows(file, [self.row, dict(self.row, area=-2)])
            self.assertEqual(old_bytes, file.read_bytes())


class CableTemperature(unittest.TestCase):
    def setUp(self):
        from cable_catalog import standard_rows
        self.raw = next(r for r in standard_rows() if r["name"] == "BFOU 2x6/6 0,6/1 kV")

    def test_hot_ambient_preserves_cable_but_removes_stale_ratings(self):
        from cable_catalog import configure, rating_issue, CUSTOM
        from engineering import evaluate
        from project import new_project
        for temp, expected in [(85, "no_table"), (90, "no_margin"), (91.5, "no_margin")]:
            with self.subTest(temp=temp):
                row = configure(self.raw, temperature=temp)
                self.assertEqual(row["rating_status"], expected)
                data = apply_profile({"length": 30, "iz": 100}, row)
                self.assertEqual(data["ambient_temp"], temp)
                self.assertNotIn("iz", data)
                self.assertEqual(data["x_ohm_km"], self.raw["x50"])
        hot = configure(self.raw, installation=CUSTOM, temperature=90, manual_factor=2, manual_ref="Test")
        self.assertNotIn("ampacity", hot)
        d = apply_profile({}, configure(self.raw, temperature=70))
        self.assertAlmostEqual(d["iz"], self.raw["ampacity"] * .67)
        d.update(ambient_temp=90, length=10)
        self.assertEqual(rating_issue(d)[0], "no_margin")
        p = new_project("Test")
        p["nodes"] = [
            dict(id="T", name="T", kind="board", x=0,y=0, data=dict(system="AC3",voltage=400,ln_voltage=230,existing_a=0,network_neutral="N")),
            dict(id="L", name="L", kind="lamp", x=0,y=100,data=dict(kw=.05,pf=.9))]
        p["edges"] = [dict(id="K",source="T",target="L",data=dict(d,phase="L1-N",neutral_iz=100))]
        checks = {r["key"]:r for r in evaluate(p) if r["id"]=="K"}
        for key in ("ampacity","neutral_ampacity"):
            self.assertEqual(checks[key]["status"], "fail")
            self.assertIn("Ingen termisk margin", checks[key]["detail"])
        self.assertEqual(checks["protection"]["status"], "pending")

    def test_pvc_and_documented_high_temperature_company_row(self):
        from cable_catalog import configure, standard_rows, WIRE_A1
        pvc = next(r for r in standard_rows() if r.get("method")=="PVC70")
        self.assertEqual(configure(pvc, installation=WIRE_A1, temperature=65)["rating_status"], "no_table")
        self.assertEqual(configure(pvc, installation=WIRE_A1, temperature=70)["rating_status"], "no_margin")
        row = dict(name="Test – varmebestandig", area=6, reference="Syntetisk produsenttabell, s. 9",
                   conditions="Testinstallasjon", ampacity=20, factor=1, temperature=90, conductor_limit=120)
        self.assertEqual(apply_profile({}, configure(row, temperature=90))["iz"], 20)
        self.assertNotIn("ampacity", configure(row, temperature=91))
        self.assertNotIn("ampacity", configure(dict(row, conductor_limit=None), temperature=90))
        self.assertEqual(configure(self.raw, temperature="-10,5")["temperature"], -10.5)
        cooler = dict(self.raw, conductor_limit=80)
        self.assertEqual(configure(cooler, temperature=45)["rating_status"], "no_table")
        self.assertEqual(configure(cooler, temperature=80)["rating_status"], "no_margin")
        warmer = dict(self.raw, conductor_limit=105)
        self.assertEqual(configure(warmer, temperature=90)["rating_status"], "no_table")
        with self.assertRaisesRegex(ValueError, "ledertemperatur"):
            normalized(dict(cooler, conductor_limit="ukjent"))

    def test_course_conditions_before_and_after_catalogue_selection(self):
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        from cable_table import choose_cable
        from circuit_editor import CircuitDraft
        from circuit_fields import CircuitFields
        from project import new_project
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        project = new_project("Test")
        project["nodes"] = [dict(id="T",kind="board",name="T",x=0,y=0,data=dict(system="AC3",voltage=400,frequency=50)),
                            dict(id="L",kind="lamp",name="L",x=0,y=100,data=dict(kw=.1,pf=.9))]
        key = ("edge", "K")
        project["edges"] = [dict(id="K",source="T",target="L",data={"kind":"cable"})]
        draft = CircuitDraft(project)
        edge = draft.items[key]
        def edit(**changes):
            book = ttk.Notebook(root)
            fields = CircuitFields(book, draft.project, key)
            for k, value in changes.items():
                fields.variables[k].set(value)
            draft.apply_fields(key, fields.values(), "")
            book.destroy()
        def descendants(w):
            for c in w.winfo_children():
                yield c
                yield from descendants(c)
        def pick(accept):
            errors = []
            def interact():
                win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                try:
                    controls = list(descendants(win))
                    names = {w.winfo_name(): w for w in controls}
                    self.assertFalse({"ambient", "installation", "length", "neutral_same", "neutral_ref"} & names.keys())
                    tree = next(w for w in controls if isinstance(w, ttk.Treeview))
                    names["cores"].set("2")
                    names["area"].set("6")
                    names["product_search"].insert(0, "BFOU")
                    win.update()
                    selected = next(i for i in tree.get_children() if tree.set(i, "name") == self.raw["name"])
                    tree.selection_set(selected)
                    win.geometry("940x570")
                    win.update()
                    row_height = int(ttk.Style(win).lookup("Treeview", "rowheight") or 25)
                    self.assertGreaterEqual(tree.winfo_height(), 4 * row_height)
                    shown = " ".join(w.get("1.0", "end") for w in controls if isinstance(w, tk.Text))
                    self.assertIn("R90", shown)
                    if accept:
                        self.assertIn("Ingen termisk margin", shown)
                    label = "Bruk valgt kabel" if accept else "Avbryt"
                    next(w for w in controls if isinstance(w, ttk.Button) and w["text"] == label).invoke()
                except Exception as exc:
                    errors.append(exc)
                    win.destroy()
            root.after(80, interact)
            result = choose_cable(root, draft.project, edge)
            if errors:
                raise errors[0]
            return result
        with patch("cable_table.read_company", return_value=[]):
            edit(ambient_temp="90", length="17", phase="L1–N")
            rows, chosen = pick(True)
            draft.project["settings"]["cable_table"] = rows
            draft.change_data(key, chosen)
            self.assertTrue(edge["data"]["neutral_same"])
            self.assertEqual(edge["data"]["length"], 17)
            self.assertNotIn("iz", edge["data"])
            edit(ambient_temp="45")
            self.assertEqual(edge["data"]["iz"], self.raw["ampacity"])
            self.assertEqual(edge["data"]["x_ohm_km"], self.raw["x50"])
            edit(cable_factor="0,7", cable_factor_ref="Testtabell rad 2")
            self.assertAlmostEqual(edge["data"]["iz"], self.raw["ampacity"] * .7)
            edit(cable_factor="", cable_factor_ref="")
            self.assertEqual(edge["data"]["iz"], self.raw["ampacity"])
            before = deepcopy(edge)
            self.assertIsNone(pick(False))
            self.assertEqual(edge, before)
            self.assertEqual(project["edges"][0]["data"], {"kind":"cable"})

    def test_product_chosen_before_supply_follows_the_live_installation(self):
        from cable_table import select_installed_cable
        from engineering import evaluate
        from project import new_project

        data = select_installed_cable({"length": 15}, self.raw, {})
        self.assertNotIn("iz", data)
        p = new_project("Etappe")
        p["nodes"] = [
            dict(id="T", kind="board", name="T", x=0, y=0,
                 data=dict(system="AC3", frequency=50, voltage=400, ambient_temp=45)),
            dict(id="L", kind="load", name="L", x=120, y=80, data=dict(kw=1, pf=1))]
        p["edges"] = [dict(id="K", source="T", target="L", data=data)]
        def check():
            return next(r for r in evaluate(p) if r["id"]=="K" and r["key"]=="ampacity")
        # The catalogue row has two working cores on a three-phase board.
        self.assertEqual(check()["status"], "pending")
        p["nodes"][0]["data"].update(network_neutral="N", network_secondary="Y", existing_a=0)
        p["edges"][0]["data"]["phase"] = "L2-N"
        self.assertEqual(check()["status"], "pass")
        p["nodes"][0]["data"]["ambient_temp"] = 90
        self.assertEqual(check()["status"], "fail")
        self.assertIn("Ingen termisk margin", check()["detail"])
        p["nodes"][0]["data"]["ambient_temp"] = 45
        self.assertEqual(check()["status"], "pass")
        self.assertNotIn("iz", p["edges"][0]["data"])

    def test_documented_supplement_tracks_its_physical_product(self):
        from cable_table import select_installed_cable
        from inspector import review_input_change
        dc = {"system": "DC", "ambient_temp": 45}
        old = select_installed_cable({}, self.raw, dc)
        supplemented = dict(old, dc_rho_max=.025)
        review_input_change("edge", old, supplemented, {"dc_rho_max"})
        self.assertIn("cable_basis", supplemented)
        rerated = select_installed_cable(supplemented, self.raw, dict(dc, ambient_temp=55))
        self.assertEqual(rerated["dc_rho_max"], .025)
        from cable_catalog import standard_rows
        replacement = next(r for r in standard_rows() if r["name"] == "BFOU 2x10/10 0,6/1 kV")
        self.assertNotIn("dc_rho_max", select_installed_cable(rerated, replacement, dc))

    def test_neutral_model_respects_phase_count_pe_and_reduced_neutral(self):
        from cable_catalog import standard_rows
        from cable_table import select_installed_cable
        records = standard_rows()
        def product(size):
            return next(r for r in records if r["name"] == f"RFOU {size} 0,6/1 kV")
        ac = {"system": "AC3", "network_neutral":"N", "frequency":50, "ambient_temp":45}
        first = select_installed_cable({}, product("5G6"), ac)
        self.assertTrue(first["neutral_same"])
        first.update(neutral_iz=52, neutral_ref="Eldre underlag")
        missing = select_installed_cable(first, product("4G6"), ac)
        self.assertNotIn("neutral_same", missing)
        self.assertNotIn("neutral_iz", missing)
        self.assertNotIn("neutral_ref", missing)
        self.assertEqual(missing["neutral_reference_history"][-1]["reference"], "Eldre underlag")
        self.assertTrue(select_installed_cable({"phase":"L1-N"}, product("3G6"), ac)["neutral_same"])
        self.assertNotIn("neutral_same", select_installed_cable({}, product("4x6/6"), dict(ac, network_neutral="none")))
        self.assertNotIn("neutral_same", select_installed_cable({}, product("5G6"), dict(ac, system="DC")))
        reduced = dict(name="Eksempel med redusert N", usage="unrated", area=16, n_area=10,
                       n_rho=.022, n_x=.08, neutral_model="separate", reference="Test", conditions="Test")
        data = select_installed_cable(first, reduced, ac)
        self.assertNotIn("neutral_same", data)
        self.assertEqual((data["neutral_area"], data["neutral_rho"], data["neutral_x_ohm_km"]), (10,.022,.08))



class CableChoiceScreeningWindow(unittest.TestCase):
    def test_manufacturer_filter_and_reuse_of_documented_e_factor(self):
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        from cable_table import choose_cable
        from project import new_project

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        project = new_project("Kabelvalg")
        project["nodes"] = [
            dict(id="T", name="Tavle", kind="board", x=0, y=0, data=dict(system="AC3", voltage=690, frequency=50)),
            dict(id="L", name="Last", kind="load", x=0, y=100, data=dict(kw=4, pf=1)),
        ]
        route = dict(installation="E", cable_e_circuits=8, cable_e_spacing="Uten avstand",
                     cable_e_support="Stiger, knekter mm.", cable_e_trays=1)
        edge = dict(id="K", source="T", target="L", data=dict(kind="cable", length=30, ambient_temp=35,
                                                               cable_extra_factor=.7, **route))
        project["edges"] = [edge]
        row = dict(name="Testserie A", manufacturer="Fabrikat A", area=6, temperature=35, ampacity=45,
                   factor=1, reference="Testtabell", conditions="Syntetisk grunnlag", **route)
        other_brand = dict(row, manufacturer="Fabrikat B", ampacity=25)

        def controls(widget):
            for child in widget.winfo_children():
                yield child
                yield from controls(child)

        def pick(company):
            errors = []
            def interact():
                win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                try:
                    tree = next(w for w in controls(win) if isinstance(w, ttk.Treeview))
                    self.assertEqual(len(tree.get_children()), 1)
                    tree.selection_set(tree.get_children()[0])
                    win.update()
                    next(w for w in controls(win) if isinstance(w, ttk.Button) and w["text"] == "Bruk valgt kabel").invoke()
                except Exception as exc:
                    errors.append(exc)
                    win.destroy()
            root.after(40, interact)
            with patch("cable_table.read_company", return_value=company):
                chosen = choose_cable(root, project, edge, manufacturer="Fabrikat A")
            if errors:
                raise errors[0]
            return chosen

        rows, installed = pick([row, other_brand])
        self.assertAlmostEqual(installed["iz"], 31.5)
        self.assertEqual(rows, [row])
        # Only the saved project catalogue travels to the next cable.
        project["settings"]["cable_table"] = [*rows, other_brand]
        edge["data"]["cable_extra_factor"] = .8
        _, reused = pick([])
        self.assertEqual(reused["cable_product"], row)
        self.assertAlmostEqual(reused["iz"], 36)

    def test_minimum_button_previews_candidate_and_only_apply_returns_new_product(self):
        from copy import deepcopy
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        from cable_catalog import standard_rows
        from cable_table import choose_cable, cable_network, select_installed_cable
        from equipment_library import supplied_profiles
        from project import load_project

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        base = Path(__file__).resolve().parents[1]
        project = load_project(base / "examples" / "Automatsikring-C16.voltverk")
        breaker = next(n for n in project["nodes"] if n["kind"] == "breaker")
        breaker["data"] = next(p["data"] for p in supplied_profiles() if p["id"] == "ABB-S201-B16")
        edge = next(e for e in project["edges"] if e["data"].get("kind") == "cable")
        edge["data"] = dict(kind="cable", length=200, phase="L1-N")
        raw = next(r for r in standard_rows() if r["family"] == "BFOU" and r.get("cores") == 2
                   and r.get("area") == 2.5 and r.get("equal_working_cores") == 2)
        edge["data"] = select_installed_cable(edge["data"], raw, cable_network(project,edge))
        snapshot = deepcopy(project)

        def descendants(w):
            for child in w.winfo_children():
                yield child
                yield from descendants(child)

        def choose(accept, *, expected_area="4", expected_overload="Avvik"):
            errors = []
            def interact():
                win = next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                try:
                    controls = list(descendants(win))
                    tree = next(w for w in controls if isinstance(w,ttk.Treeview))
                    tabs = next(w for w in controls if isinstance(w,ttk.Notebook))
                    self.assertEqual(tabs.tab(tabs.select(), "text"), "Vurdering i kursen")
                    self.assertEqual(tree.set(tree.selection()[0],"fit"), "Under I₅")
                    var = next(w for w in controls if w.winfo_name()=="area")
                    var.set("2,5")
                    win.update()
                    row = next(i for i in tree.get_children() if tree.set(i,"name")==raw["name"])
                    tree.selection_set(row)
                    win.update()
                    buttons = {w["text"]: w for w in controls if isinstance(w,ttk.Button)}
                    buttons["Vis minste kandidat"].invoke()
                    win.update()
                    picked = tree.selection()[0]
                    self.assertEqual(tree.set(picked,"area"), expected_area)
                    self.assertEqual(tree.set(picked,"fit"), "Mulig")
                    self.assertEqual(tree.set(picked,"overload"), expected_overload)
                    review = next(w for w in controls if isinstance(w,tk.Text)
                                  and str(w).startswith(tabs.select()))
                    self.assertIn("Kortslutning ved kursenden", review.get("1.0","end"))
                    self.assertEqual(project,snapshot)
                    buttons["Bruk valgt kabel" if accept else "Avbryt"].invoke()
                except Exception as exc:
                    errors.append(exc)
                    win.destroy()
            root.after(30,interact)
            with patch("cable_table.read_company",return_value=[]):
                result = choose_cable(root,project,edge)
            if errors:
                raise errors[0]
            return result
        self.assertIsNone(choose(False))
        rows, chosen = choose(True)
        self.assertEqual(chosen["cable_product"]["area"], 4)
        self.assertIn(chosen["cable_basis"], rows)
        self.assertEqual(project,snapshot)
        # At 45 °C the 4 mm² cable passes the ideal-source test. The stricter I₂
        # limit needs 6 mm², which the recommendation now selects for review.
        next(n for n in project["nodes"] if n["kind"] == "motor")["data"]["kw"] = 1
        edge["data"].update(ambient_temp=45, i2_factor=.6, i2_rule_ref="Lokalt krav")
        snapshot = deepcopy(project)
        self.assertIsNone(choose(False, expected_area="6", expected_overload="Innen krav"))


class CableRouteFactors(unittest.TestCase):
    def test_additional_and_total_factors_on_the_same_route(self):
        from cable_catalog import BUNCHED, GENERAL, standard_rows
        from cable_table import larger_profiles, select_installed_cable

        raw = next(row for row in standard_rows() if row["name"] == "BFOU 2x6/6 0,6/1 kV")
        network = dict(system="AC3", frequency=60, ambient_temp=35)
        route = dict(installation=GENERAL, cable_grouping=BUNCHED, cable_extra_factor=.7)
        installed = select_installed_cable(route, raw, network)
        self.assertAlmostEqual(installed["iz"], raw["ampacity"] * 1.10 * .85 * .7)
        self.assertEqual(select_installed_cable(installed, raw, network), installed)
        larger = larger_profiles(installed)
        self.assertTrue(larger)
        for row in larger:
            self.assertAlmostEqual(row["factor"], 1.10 * .85 * .7)
        override = dict(route, cable_factor=.5, cable_factor_ref="Syntetisk samlet faktor")
        overridden = select_installed_cable(override, raw, network)
        self.assertAlmostEqual(overridden["iz"], raw["ampacity"] * .5)
        self.assertEqual(larger_profiles(overridden), [])
        for invalid in (0, -1, "nan", "abc"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                select_installed_cable(dict(route, cable_extra_factor=invalid), raw, network)

    def test_layout_change_requires_matching_current_rating(self):
        from cable_catalog import GENERAL, standard_rows
        from cable_table import select_installed_cable
        from circuit_editor import CircuitDraft

        layout = dict(installation="E", cable_e_circuits=8, cable_e_spacing="Uten avstand",
                      cable_e_support="Stiger, knekter mm.", cable_e_trays=1)
        network = dict(system="AC3", frequency=60, ambient_temp=35)
        rated = dict(layout, name="Kabel fra testtabell", area=6, ampacity=50, factor=1,
                     temperature=35, reference="Øving rad 1", conditions="Metode E ved 35 °C")
        self.assertEqual(select_installed_cable(layout, rated, network)["iz"], 50)
        for different in (dict(cable_e_circuits=6), dict(cable_e_spacing="Med avstand"),
                          dict(cable_e_trays=2), dict(cable_e_support="Perforert kabelbro")):
            with self.subTest(different=different):
                self.assertNotIn("iz", select_installed_cable(dict(layout, **different), rated, network))
        raw = next(r for r in standard_rows() if r["name"] == "BFOU 2x6/6 0,6/1 kV")
        self.assertNotIn("iz", select_installed_cable(dict(layout, cable_factor=.8,
                             cable_factor_ref="B.4 i en annen forlegning"), raw, network))
        prior = select_installed_cable(dict(installation=GENERAL, cable_factor=.8,
                                             cable_factor_ref="Syntetisk B.4-grunnlag"), raw, network)
        self.assertIn("iz", prior)
        project = dict(settings={}, nodes=[
            dict(id="T", kind="board", name="Test", x=0, y=0, data=network),
            dict(id="L", kind="load", name="Last", x=1, y=1, data={})],
            edges=[dict(id="W", name="W", source="T", target="L", data=prior)])
        draft = CircuitDraft(project)
        draft.apply_fields(("edge", "W"), layout, "W")
        data = draft.project["edges"][0]["data"]
        for stale in ("iz", "cable_factor", "cable_factor_ref"):
            self.assertNotIn(stale, data)
        self.assertIn("r90", data["cable_basis"])

        # Project integrations can edit route data directly. Recheck the saved rating
        # in the calculation as well, even if the cable window has never been opened.
        from cable_overview import cable_overview
        e = project["edges"][0]
        project["nodes"][0]["data"].update(voltage=400, existing_a=0)
        project["nodes"][1]["data"].update(kw=2, pf=1)
        e["data"] = select_installed_cable(layout, rated, network)
        self.assertEqual(cable_overview(project, e)["iz_a"], 50)
        e["data"]["cable_e_circuits"] = 12
        self.assertIsNone(cable_overview(project, e)["iz_a"])


if __name__ == "__main__":
    unittest.main()
