"""Regression checks for route-based names and compatibility across refreshes."""
import copy
import unittest
import json
from pathlib import Path

import openapi_spec
from extract_api_spec import load_collections, merge_folders, apply_naming_overrides
from naming_overrides import NAMING_OVERRIDES, RELEASED_ID_ALIASES


class NamingOverridesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        here = Path(__file__).parent
        cls.raw = {name: merge_folders(folders)
                   for name, folders in load_collections(here / 'postman', here / 'supplemental').items()}

    def resolved(self, area):
        return apply_naming_overrides(area, self.raw[area])

    def command(self, area, group, name):
        folder = next(g for g in self.resolved(area) if g['group'] == group)
        return next(e for e in folder['endpoints']
                    if name in [e['command'], *e.get('aliases', [])])

    def test_every_override_matches_a_collection_endpoint_or_an_openapi_operation(self):
        for area, overrides in NAMING_OVERRIDES.items():
            identities = {(g['group'], e['method'], e['path'])
                          for g in self.raw[area] for e in g['endpoints']}
            doc = openapi_spec.load(area)
            operations = {(e['method'], e['path']) for _, e in openapi_spec.operations(doc)} if doc else set()
            unmatched = {o for o in set(overrides) - identities if o[1:] not in operations}
            self.assertFalse(unmatched, area)

    def test_names_do_not_depend_on_numeric_collision_suffixes(self):
        for area, overrides in NAMING_OVERRIDES.items():
            folders = copy.deepcopy(self.raw[area])
            # Simulate Postman reordering/name normalization changes. Explicit
            # routes must keep their public names regardless of generated names.
            for g in folders:
                for e in g['endpoints']:
                    if (g['group'], e['method'], e['path']) in overrides:
                        e['command'] = 'upstream-renamed-99'
            self.assertEqual(self.resolved(area), apply_naming_overrides(area, folders))

    def test_no_override_keeps_a_numbered_alias(self):
        numbered = [(area, group, alias) for area, overrides in NAMING_OVERRIDES.items()
                    for group, _, aliases in overrides.values() for alias in aliases
                    if alias.rsplit('-', 1)[-1].isdigit()]
        self.assertEqual(numbered, [])

    def test_voice_resume_keeps_its_original_meaning(self):
        area = 'Webex Contact Center'
        self.assertEqual(self.command(area, 'tasks', 'resume')['path'], '/v1/tasks/{taskId}/unhold')
        self.assertEqual(self.command(area, 'tasks', 'resume-digital')['path'], '/v1/tasks/{taskId}/resume')
        self.assertEqual(self.command(area, 'tasks', 'resume-recording')['path'], '/v1/tasks/{taskId}/record/resume')

    def test_redundant_id_names_are_shortened_in_every_area(self):
        for area in self.raw:
            for group in self.resolved(area):
                for ep in group['endpoints']:
                    self.assertNotIn(ep['command'], ('get-id', 'delete-id', 'patch-id', 'update-id'))

    def test_only_released_id_names_remain_aliases(self):
        area = 'Webex Contact Center'
        for group, names in RELEASED_ID_ALIASES[area].items():
            for name in names:
                ep = self.command(area, group, name)
                self.assertEqual(ep['command'], name[:-3])
        for name in ('get', 'update', 'patch'):
            ep = self.command(area, 'organization-setting', name)
            self.assertEqual(ep['aliases'], [])

    def test_released_id_aliases_match_collection_endpoints(self):
        for area, groups in RELEASED_ID_ALIASES.items():
            for group, names in groups.items():
                for name in names:
                    self.command(area, group, name)

    def test_live_monitoring_keeps_released_names_as_aliases(self):
        area = 'Webex Contact Center'
        groups = {g['group']: g for g in self.resolved(area)}
        self.assertNotIn('call-monitoring', groups)
        self.assertEqual(groups['call-monitor']['aliases'], ['call-monitoring'])
        renames = {
            'create': 'create-request', 'barge-in': 'barge-in-request',
            'whisper-coach': 'whisper-coach-request', 'hold': 'hold-request',
            'unhold': 'unhold-request', 'end': 'end-request',
            'delete': 'delete-request', 'list-sessions': 'get-sessions',
        }
        for name, old in renames.items():
            ep = self.command(area, 'call-monitor', name)
            self.assertEqual(ep['command'], name)
            self.assertEqual(ep['aliases'], [old])
            self.assertTrue(ep['path'].startswith('/v1/monitor'))

    def test_monitoring_configurations_have_unaliased_names(self):
        area = 'Webex Contact Center'
        groups = {g['group']: g for g in self.resolved(area)}
        self.assertNotIn('call-monitoring-request', groups)
        config = groups['call-monitoring-config']
        self.assertEqual(sorted(e['command'] for e in config['endpoints']),
                         ['create', 'delete', 'delete-references', 'get', 'list', 'patch', 'update'])
        for ep in config['endpoints']:
            self.assertEqual(ep['aliases'], [])
            self.assertIn('/call-monitoring', ep['path'])
        self.assertEqual(self.command(area, 'call-monitoring-config', 'list')['path'],
                         '/organization/{orgid}/v2/call-monitoring')
        users = self.command(area, 'users', 'list-by-call-monitoring-config')
        self.assertEqual(users['aliases'], ['list-call-monitoring-id'])

    def test_placeholder_body_keys_are_not_flags(self):
        from extract_api_spec import parse_body_fields
        fields, complex_body = parse_body_fields('{"comment": "<string>", "key_0": 8656, "key_1": true}')
        self.assertEqual([f['name'] for f in fields], ['comment'])
        self.assertFalse(complex_body)

    def test_shortening_rejects_a_collision_instead_of_numbering(self):
        folders = [{'group': 'example', 'original_folders': ['Example'], 'endpoints': [
            {'command': 'get-id', 'method': 'GET', 'path': '/example/{id}'},
            {'command': 'get', 'method': 'GET', 'path': '/different'},
        ]}]
        with self.assertRaisesRegex(ValueError, 'Duplicate command or alias'):
            apply_naming_overrides('Webex Admin', folders)

    def test_flow_versions_and_routes_remain_distinct(self):
        area = 'Webex Contact Center'
        self.assertEqual(self.command(area, 'flow', 'import-legacy')['path'],
                         '/flow-store/{orgId}/project/{projectId}/flows:import')
        self.assertEqual(self.command(area, 'flow', 'import')['path'],
                         '/{orgId}/project/{projectId}/v2/flows:import')

    def test_current_flow_routes_are_consolidated(self):
        for group in self.resolved('Webex Contact Center'):
            if group['group'] not in ('flow', 'activities', 'events', 'templates'):
                continue
            for ep in group['endpoints']:
                self.assertFalse(ep['command'].endswith('-direct'))
                if not ep['command'].endswith('-legacy'):
                    self.assertFalse(ep['path'].startswith('/flow-store/'))
        choices = self.command('Webex Contact Center', 'activities', 'get-input-choices')
        self.assertIn('search', [p['name'] for p in choices['query_params']])
        self.assertNotIn('mode', [p['name'] for p in choices['query_params']])
        self.assertEqual(self.command('Webex Contact Center', 'templates', 'list-flow')['path'], '/templates')

    def test_missing_replacement_route_fails_extraction(self):
        area = 'Webex Contact Center'
        folders = copy.deepcopy(self.raw[area])
        for folder in folders:
            folder['endpoints'] = [e for e in folder['endpoints'] if e['path'] != '/templates']
        with self.assertRaisesRegex(ValueError, 'Missing replacement'):
            apply_naming_overrides(area, folders)

    def test_hds_duplicates_are_merged_but_distinct_routes_survive(self):
        groups = self.resolved('Webex Messaging')
        self.assertNotIn('hybrid-data-security', [g['group'] for g in groups])
        hds = next(g for g in groups if g['group'] == 'hds')
        self.assertEqual(len(hds['endpoints']), 13)
        self.assertEqual(len({(e['method'], e['path']) for e in hds['endpoints']}), 13)
        self.assertIn('hybrid-data-security', hds['aliases'])

    def test_new_scoped_call_controls(self):
        for name in ['dial', 'answer', 'hangup', 'list', 'get']:
            ep = self.command('Webex Cloud Calling', 'call-controls-for-me', name)
            self.assertIn('/members/me/', ep['path'])

    def test_metrics_move_preserves_analytics_host(self):
        from generate_cli import resolve_base_url
        spec = json.loads((Path(__file__).parent / 'api_spec.json').read_text())
        self.assertFalse(any(g['group'] in ('metrics', 'calling-metrics') for g in spec['Webex Admin']))
        group = next(g for g in spec['Webex Cloud Calling'] if g['group'] == 'metrics')
        ep = group['endpoints'][0]
        self.assertEqual(ep['command'], 'get-call-quality-stats')
        self.assertEqual(resolve_base_url('Webex Cloud Calling', ep['path'], 'wrong-host'), 'analytics')

    def test_queue_names_keep_selection_method_without_parameter_suffixes(self):
        for name in ['list-agent-based', 'list-skill-based', 'list-team-based',
                     'list-by-skill-profile', 'list-by-dynamic-skills', 'list-by-user-skill-profile']:
            self.command('Webex Contact Center', 'contact-service-queue', name)


if __name__ == '__main__':
    unittest.main()
