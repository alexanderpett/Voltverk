"""Project-level acceptance for mixed offshore and accommodation design bases."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering import evaluate, resolve_settings
from equipment_library import supplied_profiles
from project import load_project, new_project, save_project
from standard_basis import boundary_settings, project_basis


def board_project():
    project = new_project('Øvingsplattform')
    project['settings'].setdefault('defaults', {})['standard_profile'] = 'offshore'
    product = next(p['data'] for p in supplied_profiles() if p['data'].get('order_code') == '5SL6316-7')

    def node(uid, kind, **data):
        return dict(id=uid, name=uid, kind=kind, x=0, y=0, data=data)

    def link(uid, source, target, **data):
        return dict(id=uid, source=source, target=target, data={'kind': 'wire', **data})

    project['nodes'] = [
        node('S', 'source', system='AC3', voltage=400, frequency=50, earthing='TN-S'),
        node('TA', 'board', capacity=160, existing_a=0),
    ]
    project['edges'] = [link('inlet', 'S', 'TA')]
    for group in ('process', 'living'):
        board, breaker, load = (f'{group}-{kind}' for kind in ('board', 'breaker', 'load'))
        project['nodes'].extend([node(board, 'board', capacity=100, existing_a=0),
                                 node(breaker, 'breaker', **deepcopy(product)), node(load, 'load', kw=5, pf=1)])
        project['edges'].extend([link(f'{group}-feed', 'TA', board),
                                 link(f'{group}-internal', board, breaker),
                                 link(f'{group}-cable', breaker, load, kind='cable', area=4, iz=24, length=15)])
    return project


def data_of(project, scope, uid):
    return next(item['data'] for item in project[scope] if item['id'] == uid)


class MixedFacilityAcceptance(unittest.TestCase):
    def test_process_board_supply_remains_offshore_when_accommodation_circuits_change(self):
        p = board_project()
        data_of(p, 'nodes', 'living-board')['standard_profile'] = 'quarters'
        cable = data_of(p, 'edges', 'living-cable')
        cable.update(i2_factor=1.1, i2_rule_ref='Øvingsspesifikasjon EL-07 §3')
        snapshot = deepcopy(p)
        expected = {'living-feed': 'offshore', 'living-cable': 'quarters', 'process-cable': 'offshore'}
        for uid, profile in expected.items():
            self.assertEqual(resolve_settings(p, 'edge', uid)['standard_profile'], profile)
        rows = [r for r in evaluate(p) if r['key'] == 'i2' and r['scope'] == 'edge']
        by_id = {r['id']: r for r in rows}
        self.assertIn('IEC 60079-14', by_id['process-cable']['standard'])
        self.assertIn('NEK 400', by_id['living-cable']['standard'])
        self.assertNotIn('60079', by_id['living-cable']['standard'])
        self.assertEqual(by_id['living-cable']['criterion_reference'], cable['i2_rule_ref'])
        self.assertAlmostEqual(by_id['living-cable']['limit'], 26.4)
        self.assertNotEqual(by_id['process-cable']['criterion_reference'], cable['i2_rule_ref'])
        self.assertEqual(p, snapshot)
        with TemporaryDirectory() as folder:
            file = Path(folder) / 'Boligkvarter Ø.voltverk'
            save_project(p, file)
            reloaded = load_project(file)
            self.assertEqual(reloaded, snapshot)
            self.assertEqual(resolve_settings(reloaded, 'node', 'living-load')['standard_profile'], 'quarters')

    def test_local_only_at_board_or_cable_does_not_change_the_next_object(self):
        p = board_project()
        board = data_of(p, 'nodes', 'living-board')
        board.update(standard_profile='quarters', local_only_settings=['standard_profile', 'standard'])
        self.assertEqual(resolve_settings(p, 'node', 'living-board')['standard_profile'], 'quarters')
        self.assertEqual(resolve_settings(p, 'edge', 'living-cable')['standard_profile'], 'offshore')
        cable = data_of(p, 'edges', 'living-cable')
        cable.update(standard_profile='custom', standard='Dok. P-41:2020',
                     local_only_settings=['standard', 'standard_profile'])
        self.assertEqual(resolve_settings(p, 'edge', 'living-cable')['standard'], 'Dok. P-41:2020')
        self.assertEqual(resolve_settings(p, 'node', 'living-load')['standard_profile'], 'offshore')
        del board['local_only_settings']
        self.assertEqual(resolve_settings(p, 'node', 'living-load')['standard_profile'], 'quarters')
        del board['standard_profile']
        self.assertEqual(resolve_settings(p, 'node', 'living-load')['standard_profile'], 'offshore')

    def test_base_default_and_legacy_free_text_keep_their_distinct_requirements(self):
        p = board_project()
        p['settings'].pop('defaults')  # Serialized version-2 project with no standard or edition chosen.
        wanted = project_basis(new_project())
        self.assertIn('NEK 400', wanted['standard'])
        self.assertIn('IEC 60364', wanted['standard'])
        self.assertEqual(resolve_settings(p, 'edge', 'process-cable')['standard'], wanted['standard'])
        for key in ('drop_limit', 'endpoint_time_limit'):
            self.assertIsNone(wanted.get(key))
        literal = 'Grunnlagsdokument EL 05, rev. C; IEC 61892-2:2019'
        p['settings']['defaults'] = {'standard': literal}
        before = deepcopy(p)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'Eksisterende prosjekt.voltverk'
            save_project(p, path)
            copy = load_project(path)
        result = resolve_settings(copy, 'edge', 'process-cable')
        self.assertEqual(result['standard'], literal)
        self.assertFalse(result.get('i2_rule_ref'))
        row = next(r for r in evaluate(copy) if r['key'] == 'i2' and r['id'] == 'process-cable')
        self.assertEqual(row['standard'], literal)
        self.assertEqual(row['status'], 'pending')
        self.assertIsNone(row['limit'])
        self.assertEqual(copy, before)

    def test_secured_accommodation_scope_survives_alternate_and_parallel_supplies(self):
        p = load_project(Path(__file__).resolve().parents[1] / 'examples' / 'AB-fordeling.voltverk')
        p['settings']['defaults'].pop('standard', None)
        p['settings']['defaults']['standard_profile'] = 'offshore'
        data_of(p, 'nodes', 'S2')['standard_profile'] = 'base'
        p['settings']['scenarios']['Parallelle'] = {'QS': 'closed'}
        cases = ('Normaldrift', 'A forsyner B', 'Parallelle')
        for case in cases:
            p['settings']['scenario'] = case
            self.assertTrue(resolve_settings(p, 'edge', 'WB').get('standard_conflict'), case)
        data_of(p, 'nodes', 'TB')['standard_profile'] = 'quarters'
        for case in cases:
            with self.subTest(case=case):
                p['settings']['scenario'] = case
                cfg = resolve_settings(p, 'edge', 'WB')
                self.assertEqual(cfg['standard_profile'], 'quarters')
                self.assertFalse(cfg.get('standard_conflict'))
                rows = [r for r in evaluate(p) if r['id'] == 'WB' and r['scope'] == 'edge']
                self.assertTrue(rows)
                self.assertTrue(all('NEK 400' in r['standard'] and '60079' not in r['standard'] for r in rows))

    def test_imported_branch_keeps_its_standard_and_partial_rule(self):
        p = board_project()
        p['settings']['defaults'].update(i2_factor=.8, i2_rule_ref='Prosjektkrav K-12')
        legacy_defaults = {'standard': ['IEC 61892', 'IEC 60364'], 'voltage': 400,
                           'i2_factor': 1.2, 'i2_rule_ref': 'Importert krav I-13'}
        imported_branch = {'standard_profile': 'quarters', 'i2_factor': 1.1}
        p['settings']['branches'] = {'living-board': boundary_settings(legacy_defaults, imported_branch)}
        edge = resolve_settings(p, 'edge', 'living-cable')
        self.assertEqual(edge['standard_profile'], 'quarters')
        self.assertEqual(edge['_sources']['standard'], 'Gren living-board')
        self.assertEqual(edge['i2_factor'], 1.1)
        self.assertNotIn('i2_rule_ref', edge)
        self.assertEqual(resolve_settings(p, 'edge', 'process-cable')['i2_rule_ref'], 'Prosjektkrav K-12')

        by_id = {row['id']: row for row in evaluate(p) if row['key'] == 'i2' and row['scope'] == 'edge'}
        self.assertEqual(by_id['living-cable']['status'], 'pending')
        self.assertIsNone(by_id['living-cable']['limit'])
        self.assertFalse(by_id['living-cable']['criterion_reference'])
        self.assertEqual(by_id['process-cable']['criterion_reference'], 'Prosjektkrav K-12')
