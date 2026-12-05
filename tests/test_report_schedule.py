import unittest

from report_print import circuit_schedule, scope_items, scope_snapshot, source_schedule


class ReportSchedules(unittest.TestCase):
    def test_source_keeps_different_types_and_incomplete_cases_separate(self):
        data = {"source_studies": {
            "3P": {"max": {"mode": "ik", "ik": 4.2, "pf": 0.2}, "min": {"mode": "ik"}, "reference": "Two generators"},
            "LL": {"min": {"mode": "rx", "r": 0.2, "x": 0}, "max": {"mode": "rx"}, "reference": "One generator"},
        }}
        rows = list(source_schedule([{"id": "AC", "data": data},
                                     {"id": "DC", "data": {"system": "DC", "dc_umin": 20, "dc_rmax": 0.1}}]))
        self.assertEqual([row[1:3] for row in rows], [("Trefase", "Maks."), ("L–L", "Min."), ("DC", "Min.")])
        self.assertIn("X 0 Ω", rows[1][3])
        self.assertEqual(rows[2][4], "Kilde mangler")

    def test_selected_cable_keeps_both_drops_and_qualified_values_only(self):
        project = {"nodes": [{"id": i, "name": i, "data": {}} for i in "ABC"], "edges": [
            {"id": "e", "source": "A", "target": "B", "data": {"length": 24, "area": 4}},
            {"id": "f", "source": "B", "target": "C", "data": {}},
        ]}
        results = [
            {"scope": "edge", "id": "e", "key": "drop", "status": "pending", "segment_drop_v": 1.2,
             "segment_drop_pct": 0.3, "total_drop_v": 2.4, "total_drop_pct": 0.6},
            {"scope": "edge", "id": "e", "key": "ampacity", "status": "skipped", "actual": 42, "limit": 70},
            {"scope": "edge", "id": "f", "key": "ampacity", "status": "pass", "actual": 42, "limit": 70},
        ]
        nodes, edges, bounds, rows = scope_snapshot(project, results, scope_items(project, "selected", [("edge", "e")]))
        report = list(circuit_schedule(edges, rows, {n["id"]: n["name"] for n in nodes + bounds}))
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0][1:], ("A (grensesnitt) → B (grensesnitt)", "4 mm²\n24 m",
                                         "—", "—", "1,2 V / 0,3 %", "2,4 V / 0,6 %"))
