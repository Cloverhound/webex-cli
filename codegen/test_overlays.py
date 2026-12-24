"""Checks the API facts in codegen/overlays and how codegen applies them."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path

import openapi_spec
import overlays
from extract_api_spec import load_collections, merge_openapi
from generate_cli import generate_area_file, generate_facts_file, operation, resolve_op_refs, served_route
from generate_skills import generate_command_reference

EVIDENCE = {'kind': 'live-probe', 'date': '2026-12-20', 'source': 'PR #1'}


def action(target, update, evidence=EVIDENCE):
    a = {'target': target, 'update': update}
    if evidence is not None:
        a['x-webex-evidence'] = evidence
    return a


def spec(paths):
    return {'openapi': '3.0.0', 'paths': paths}


class TargetTest(unittest.TestCase):
    def test_names_quoted_names_and_indexes(self):
        self.assertEqual(overlays.parse_target("$.paths['/a/{id}'].get.parameters[0]"),
                         ['paths', '/a/{id}', 'get', 'parameters', 0])
        self.assertEqual(overlays.parse_target('$'), [])
        self.assertEqual(overlays.parse_target("$.components.schemas['It\\'s']"), ['components', 'schemas', "It's"])

    def test_wildcards_filters_and_descent_are_refused(self):
        for target in ('$.paths.*', "$.paths[?(@.get)]", '$..get', 'paths.x', "$.paths['/a'].get[*]"):
            with self.assertRaises(ValueError, msg=target):
                overlays.parse_target(target)


class ApplyTest(unittest.TestCase):
    def test_an_update_merges_objects_and_replaces_other_values(self):
        doc = spec({'/a': {'get': {'summary': 'old', 'tags': ['x'], 'x-webex-errors': {'one': {}}}}})
        overlays.apply(doc, {'actions': [
            action("$.paths['/a'].get", {'summary': 'new', 'tags': ['y'], 'x-webex-errors': {'two': {}}})]})
        got = doc['paths']['/a']['get']
        self.assertEqual({k: v for k, v in got.items() if k != overlays.EVIDENCE_OF},
                         {'summary': 'new', 'tags': ['y'], 'x-webex-errors': {'one': {}, 'two': {}}})

    def test_each_key_an_action_sets_records_its_evidence(self):
        doc = {'components': {'schemas': {'Thing': {'required': ['a'], 'properties': {'a': {'type': 'string'}}}}}}
        overlays.apply(doc, {'actions': [
            action('$.components.schemas.Thing', {'required': ['a', 'b'], 'properties': {
                'a': {'x-webex-clear': 'never'}, 'b': {'nullable': False}}})]})
        thing = doc['components']['schemas']['Thing']
        self.assertEqual(thing[overlays.EVIDENCE_OF], {'required:b': 'PR #1'})
        self.assertNotIn(overlays.EVIDENCE_OF, thing['properties'])
        self.assertEqual(thing['properties']['a'][overlays.EVIDENCE_OF], {'x-webex-clear': 'PR #1'})
        self.assertEqual(thing['properties']['b'][overlays.EVIDENCE_OF], {'nullable': 'PR #1'})

    def test_a_probes_evidence_is_cited_by_its_path(self):
        self.assertEqual(overlays.evidence_ref({'x-webex-evidence': {'probe': 'probes/x.sh'}}),
                         'codegen/overlays/probes/x.sh')

    def test_a_target_that_matches_nothing_fails(self):
        with self.assertRaisesRegex(ValueError, 'matches no object'):
            overlays.apply(spec({}), {'actions': [action("$.paths['/gone'].get", {'x-webex-org-in-body': True})]})

    def test_an_action_without_evidence_fails(self):
        doc = spec({'/a': {'get': {}}})
        with self.assertRaisesRegex(ValueError, 'no x-webex-evidence'):
            overlays.apply(doc, {'actions': [action("$.paths['/a'].get", {'x-webex-notes': 'n'}, evidence=None)]})
        for evidence, message in (
                (dict(EVIDENCE, kind='hunch'), 'kind must be'),
                (dict(EVIDENCE, date='December'), 'needs a date'),
                ({'kind': 'docs', 'date': '2026-12-20'}, 'needs a probe script or a source'),
                ({'kind': 'live-probe', 'date': '2026-12-20', 'probe': 'probes/x.sh', 'org': 'Acme'}, 'needs an org'),
                ({'kind': 'live-probe', 'date': '2026-12-20', 'probe': 'probes/x.sh', 'org': ['dev', 'Acme']}, 'needs an org'),
                ({'kind': 'live-probe', 'date': '2026-12-20', 'probe': 'probes/x.sh', 'org': []}, 'needs an org'),
                ({'kind': 'live-probe', 'date': '2026-12-20', 'probe': 'probes/missing.sh', 'org': 'dev'},
                 'does not exist')):
            with self.assertRaisesRegex(ValueError, message):
                overlays.apply(doc, {'actions': [action("$.paths['/a'].get", {'x-webex-notes': 'n'}, evidence)]})

    def test_remove_deletes_the_node(self):
        doc = spec({'/a': {'patch': {'requestBody': {'content': {'application/json-patch+json': {}}}}}})
        overlays.apply(doc, {'actions': [
            {'target': "$.paths['/a'].patch.requestBody.content['application/json-patch+json']", 'remove': True,
             'x-webex-evidence': EVIDENCE}]})
        self.assertEqual(doc['paths']['/a']['patch']['requestBody']['content'], {})


class StubTest(unittest.TestCase):
    def test_a_route_only_postman_has_gets_an_empty_operation(self):
        doc = spec({'/a/{aId}': {'get': {'summary': 'Get'}}})
        overlays.add_stubs(doc, [{'method': 'GET', 'path': '/a/{id}'}, {'method': 'DELETE', 'path': '/a/{id}'},
                                 {'method': 'GET', 'path': '/b/{id}/'}])
        self.assertEqual(doc['paths']['/a/{aId}'], {'get': {'summary': 'Get'}, 'delete': {'x-webex-source': 'postman'}})
        self.assertEqual(doc['paths']['/b/{id}/'], {'get': {'x-webex-source': 'postman'}})

    def test_a_stubs_facts_reach_its_postman_endpoint_and_it_adds_no_command(self):
        doc = spec({'/a': {'get': {'summary': 'Get a', 'responses': {}}}})
        pm = {'method': 'GET', 'path': '/b', 'version': 0, 'command': 'get'}
        overlays.add_stubs(doc, [pm])
        overlays.apply(doc, {'actions': [action("$.paths['/b'].get", {'x-webex-notes': 'A note.'})]})
        additions, _ = merge_openapi('Webex Admin', [{'group': 'b', 'endpoints': [pm]}], doc)
        self.assertEqual(pm['facts'], {'x-webex-notes': 'A note.'})
        self.assertEqual([ep['path'] for _, ep in additions], ['/a'])


class RepositoryOverlaysTest(unittest.TestCase):
    def test_every_overlay_applies_to_its_pinned_spec(self):
        here = Path(__file__).parent
        collections = load_collections(here / 'postman', here / 'supplemental')
        for name, spec_file in openapi_spec.SPEC_FILES.items():
            with self.subTest(spec_file):
                doc = openapi_spec.load(name)
                overlays.add_stubs(doc, [ep for f in collections[name] for ep in f['endpoints']])
                overlay = overlays.load(spec_file)
                self.assertIsNotNone(overlay, f'codegen/overlays/{spec_file} is missing')
                overlays.apply(doc, overlay)

    def test_every_overlay_extends_its_own_spec(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'webex-admin.json'), 'w') as f:
                json.dump({'overlay': '1.0.0', 'extends': 'webex-device.json', 'actions': []}, f)
            with self.assertRaisesRegex(ValueError, 'extends must be webex-admin.json'):
                overlays.load('webex-admin.json', d)

    def test_notes_are_single_paragraphs(self):
        for spec_file in openapi_spec.SPEC_FILES.values():
            for a in overlays.load(spec_file)['actions']:
                self.assertNotIn('\n', a.get('update', {}).get('x-webex-notes', ''))


def endpoint(method='GET', path='/organization/{orgid}/user/{id}', **extra):
    return dict({'command': 'get', 'method': method, 'path': path}, **extra)


class GeneratedFactsTest(unittest.TestCase):
    def op(self, ep, collection='Webex Contact Center'):
        return operation(copy.deepcopy(ep), collection, 'webex', collection != 'Webex Contact Center', {})

    def test_a_note_reaches_the_operation_table_and_the_skill_reference(self):
        ep = endpoint(facts={'x-webex-notes': 'The record has no `organizationId`.'})
        source, _, _ = generate_area_file('cc', 'Webex Contact Center', 'cc', False,
                                          [{'group': 'users', 'endpoints': [ep]}], paging_overrides={})
        self.assertIn('Notes: "The record has no `organizationId`."', source)
        block = generate_command_reference('cc', [{'group': 'users', 'endpoints': [ep]}], 'Webex Contact Center')
        self.assertIn('| `get` | — |\n\n- `get`: The record has no `organizationId`.\n', block)

    def test_a_route_without_a_note_has_none(self):
        source, _, _ = generate_area_file('cc', 'Webex Contact Center', 'cc', False,
                                          [{'group': 'users', 'endpoints': [endpoint()]}], paging_overrides={})
        self.assertNotIn('Notes:', source)

    def test_a_tested_content_type_wins_over_the_documented_one(self):
        documented = 'application/json-patch+json'
        self.assertEqual(self.op(endpoint('PATCH', content_type=documented))['contentType'], documented)
        tested = endpoint('PATCH', content_type=documented, facts={'x-webex-content-type': 'application/json'})
        self.assertEqual(self.op(tested)['contentType'], '')
        self.assertEqual(self.op(endpoint('PATCH'))['contentType'], '')

    def test_an_accept_fact_wins_over_the_derived_one(self):
        ep = endpoint('DELETE', accept='text/csv, application/json', facts={'x-webex-accept': '*/*'})
        self.assertEqual(self.op(ep)['accept'], '*/*')

    def test_org_facts_reach_the_operation(self):
        source, _, _ = generate_area_file('admin', 'Webex Admin', 'webex', True, [{'group': 'people', 'endpoints': [
            endpoint('POST', '/people', command='create', facts={'x-webex-org-in-body': True}),
            endpoint('GET', '/partner/tags', command='list', facts={'x-webex-org-in-answer': 'other-orgs'}),
            endpoint('GET', '/identity/scim/{orgId}/v2/Users', command='search',
                     facts={'x-webex-org-in-answer': ['Resources[]/meta/organizationId']}),
        ]}], paging_overrides={})
        self.assertIn('OrgInBody: true', source)
        self.assertIn('OtherOrgs: true', source)
        self.assertIn('OrgFields: []string{"Resources[]/meta/organizationId"}', source)


class BodyFactsTest(unittest.TestCase):
    DOC = {'components': {'schemas': {
        'Override': {'type': 'object', 'required': ['name', 'type'], 'properties': {
            'name': {'type': 'string', 'x-webex-clear': 'never'},
            'type': {'type': 'string', 'enum': ['A', 'B', 'UNSET'], 'x-webex-write-enum': ['A', 'B']}}},
        'Set': {'allOf': [{'$ref': '#/components/schemas/Base'}, {'type': 'object', 'required': ['overrides'], 'properties': {
            'overrides': {'type': 'array', 'items': {'$ref': '#/components/schemas/Override'}},
            'skills': {'type': 'array', 'nullable': False, 'items': {'type': 'string'}},
            'parent': {'$ref': '#/components/schemas/Set'}}}]},
        'Base': {'type': 'object', 'required': ['id'], 'properties': {'id': {'type': 'string', 'readOnly': True}}},
    }}}

    def test_required_fields_and_field_facts_are_found_through_refs_all_of_and_lists(self):
        facts = openapi_spec.body_facts(self.DOC, {'$ref': '#/components/schemas/Set'})
        self.assertEqual(facts['required'][:4], ['id', 'overrides', 'overrides[]/name', 'overrides[]/type'])
        self.assertIn({'path': 'id', 'readOnly': True}, facts['fields'])
        self.assertIn({'path': 'overrides[]/name', 'clear': 'never'}, facts['fields'])
        self.assertIn({'path': 'overrides[]/type', 'writeEnum': ['A', 'B']}, facts['fields'])
        self.assertIn({'path': 'skills', 'notNull': True}, facts['fields'])

    def test_a_schema_that_holds_itself_is_walked_to_a_limit(self):
        facts = openapi_spec.body_facts(self.DOC, {'$ref': '#/components/schemas/Set'})
        self.assertLess(max(p.count('/') for p in facts['required']), 10)

    def test_facts_an_overlay_set_carry_its_evidence_and_spec_facts_none(self):
        doc = copy.deepcopy(self.DOC)
        overlays.apply(doc, {'actions': [
            action('$.components.schemas.Override', {'required': ['name', 'type', 'kind']}),
            action('$.components.schemas.Override.properties.type', {'pattern': '^[A-Z]+$', 'x-webex-immutable': True})]})
        facts = openapi_spec.body_facts(doc, {'$ref': '#/components/schemas/Override'})
        self.assertEqual(facts['requiredEvidence'], {'kind': 'PR #1'})
        self.assertIn({'path': 'type', 'writeEnum': ['A', 'B'], 'pattern': '^[A-Z]+$', 'immutable': True,
                       'evidence': {'pattern': 'PR #1', 'immutable': 'PR #1'}}, facts['fields'])
        self.assertIn({'path': 'name', 'clear': 'never'}, facts['fields'])

    def test_an_immutable_field_inside_a_list_gives_no_fact(self):
        doc = {'components': {'schemas': {'Skill': {'type': 'object', 'properties': {
            'name': {'type': 'string', 'x-webex-immutable': True}}}}}}
        schema = {'type': 'object', 'properties': {
            'skill': {'$ref': '#/components/schemas/Skill'},
            'items': {'type': 'array', 'items': {'$ref': '#/components/schemas/Skill'}}}}
        self.assertEqual(openapi_spec.body_facts(doc, schema)['fields'], [{'path': 'skill/name', 'immutable': True}])

    def test_a_body_given_as_a_query_parameter_has_its_facts(self):
        op = {'x-webex-body-in-query': 'teamDTO', 'responses': {}, 'parameters': [
            {'name': 'teamDTO', 'in': 'query', 'schema': {'type': 'object', 'required': ['name'],
                                                          'properties': {'name': {'type': 'string'}}}}]}
        ep = openapi_spec.endpoint({}, '/team', 'post', op, {})
        self.assertEqual(ep['query_params'], [])
        self.assertEqual(ep['body_facts'], {'required': ['name'], 'fields': []})

    def test_inline_list_items_and_their_inline_fields_are_walked(self):
        schema = {'type': 'object', 'properties': {'operations': {'type': 'array', 'items': {
            'type': 'object', 'required': ['method', 'data'], 'properties': {
                'method': {'type': 'string'},
                'data': {'type': 'object', 'required': ['op'], 'properties': {'op': {'type': 'string'}}}}}}}}
        self.assertEqual(openapi_spec.body_facts(self.DOC, schema)['required'],
                         ['operations[]/method', 'operations[]/data', 'operations[]/data/op'])

    def test_a_body_that_is_a_list_of_objects_has_its_items_facts(self):
        facts = openapi_spec.body_facts(self.DOC, {'type': 'array', 'items': {'$ref': '#/components/schemas/Override'}})
        self.assertEqual(facts['required'], ['[]/name', '[]/type'])
        self.assertIn({'path': '[]/type', 'writeEnum': ['A', 'B']}, facts['fields'])

    def test_fields_every_choice_requires_are_required(self):
        schema = {'oneOf': [
            {'type': 'object', 'required': ['orgId', 'searchType', 'agentId'], 'properties': {'agentId': {'type': 'string'}}},
            {'type': 'object', 'required': ['orgId', 'searchType', 'queueId']},
            {'allOf': [{'$ref': '#/components/schemas/Base'}, {'required': ['orgId']}]}]}
        self.assertEqual(openapi_spec.body_facts(self.DOC, schema)['required'], ['orgId'])
        self.assertEqual(openapi_spec.body_facts(self.DOC, {'anyOf': schema['oneOf'][:2]})['required'],
                         ['orgId', 'searchType'])

    def test_a_placeholder_name_gives_no_facts(self):
        schema = {'type': 'object', 'required': ['userName'], 'properties': {
            'userName': {'type': 'string'},
            'externalAttribute*': {'type': 'array', 'items': {'type': 'object', 'required': ['source'],
                                                              'properties': {'source': {'type': 'string', 'readOnly': True}}}}}}
        facts = openapi_spec.body_facts(self.DOC, schema)
        self.assertEqual(facts, {'required': ['userName'], 'fields': []})

    def test_a_body_that_is_a_list_of_plain_values_has_no_facts(self):
        self.assertEqual(openapi_spec.body_facts(self.DOC, {'type': 'array', 'items': {'type': 'string'}}),
                         {'required': [], 'fields': []})

    def test_body_facts_and_put_mode_reach_the_operation_literal(self):
        ep = endpoint('PUT', '/things/{id}', command='update', has_body=True, body_fields=[], complex_body=True,
                      body_facts={'required': ['name'], 'fields': [{'path': 'name', 'clear': 'never'}]},
                      facts={'x-webex-put': 'keep-omitted',
                             'x-webex-required-when': {'kind-ref': {
                                 'field': 'kind', 'in': ['X'], 'required': ['ref'],
                                 overlays.EVIDENCE_OF: {'field': 'codegen/overlays/probes/x.sh'}}}})
        source, _, _ = generate_area_file('calling', 'Webex Cloud Calling', 'webex', True,
                                          [{'group': 'things', 'endpoints': [ep]}], paging_overrides={})
        self.assertIn('Put:', source)
        self.assertIn('PutKeepOmitted', source)
        self.assertIn('Required: []string{"name"}', source)
        self.assertIn('{Field: "kind", In: []string{"X"}, Required: []string{"ref"}, '
                      'Evidence: "codegen/overlays/probes/x.sh"}', source)
        self.assertIn('{Path: "name", Clear: ClearNever}', source)

    def test_a_bulk_request_counts_no_fact_as_tested(self):
        facts = {'required': ['items[]/item/manuallyAssignable'],
                 'requiredEvidence': {'items[]/item/manuallyAssignable': 'codegen/overlays/probes/x.sh'},
                 'fields': [{'path': 'items[]/item/type', 'writeEnum': ['A'], 'evidence': {'writeEnum': 'codegen/overlays/probes/x.sh'}}]}
        ep = endpoint('POST', '/organization/{orgid}/skill/bulk', command='bulk-save', has_body=True, body_fields=[],
                      complex_body=True, body_facts=facts)
        source, _, _ = generate_area_file('cc', 'Webex Contact Center', 'cc', False,
                                          [{'group': 'skill', 'endpoints': [ep]}], paging_overrides={})
        self.assertIn('Required: []string{"items[]/item/manuallyAssignable"}', source)
        self.assertNotIn('Evidence', source)

    def test_clear_evidence_is_filed_under_the_clear_it_confirmed(self):
        ep = endpoint('PUT', '/things/{id}', command='update', has_body=True, body_fields=[], complex_body=True,
                      body_facts={'required': [], 'fields': [
                          {'path': 'a', 'clear': 'either', 'evidence': {'clear': 'p'}},
                          {'path': 'b', 'clear': 'never', 'evidence': {'clear': 'p'}},
                          {'path': 'c', 'clear': 'null', 'evidence': {'clear': 'p'}}]})
        source, _, _ = generate_area_file('calling', 'Webex Cloud Calling', 'webex', True,
                                          [{'group': 'things', 'endpoints': [ep]}], paging_overrides={})
        self.assertIn('{Path: "a", Clear: ClearEither, Evidence: map[Rule]string{RuleClearEither: "p"}}', source)
        self.assertIn('{Path: "b", Clear: ClearNever, Evidence: map[Rule]string{RuleClearNever: "p"}}', source)
        self.assertIn('{Path: "c", Clear: ClearNull, Evidence: map[Rule]string{RuleClearNull: "p"}}', source)

    def test_an_unknown_put_mode_or_clear_stops_codegen(self):
        for extra in ({'facts': {'x-webex-put': 'merge-ish'}},
                      {'body_facts': {'required': [], 'fields': [{'path': 'a', 'clear': 'sometimes'}]}}):
            ep = endpoint('PUT', '/things/{id}', command='update', has_body=True, body_fields=[], complex_body=True, **extra)
            with self.assertRaises(SystemExit):
                operation(ep, 'Webex Cloud Calling', 'webex', True, {})


class FactsNamingOperationsTest(unittest.TestCase):
    def area(self, *endpoints, area='calling', collection='Webex Cloud Calling'):
        source, _, _ = generate_area_file(area, collection, 'webex', True,
                                          [{'group': 'things', 'endpoints': list(endpoints)}], paging_overrides={})
        return source

    def test_a_route_a_fact_names_becomes_the_operations_go_name(self):
        source = self.area(
            endpoint('GET', '/things', command='list', facts={'x-webex-list-items': {'partial': 'GET /things/{thingId}'}}),
            endpoint('GET', '/things/{id}', command='get'))
        self.assertIn('CallingGetThings.ListItems = &ListItems{Partial: CallingGetThingsById}', resolve_op_refs(source))

    def test_a_route_in_another_spec_is_named_with_its_file(self):
        self.area(endpoint('GET', '/sites', command='list'), area='admin', collection='Webex Admin')
        source = self.area(endpoint('PUT', '/things/{id}', command='update', has_body=True, body_fields=[], complex_body=True,
                                    body_facts={'required': [], 'fields': [{'path': 'siteId', 'ref': 'webex-admin.json GET /sites'}]}))
        source = resolve_op_refs(source)
        self.assertIn('{Path: "siteId"}', source)
        self.assertIn('CallingPutThingsById.BodyFacts.Fields[0].Ref = &Ref{List: AdminGetSites}', source)

    def test_a_list_can_name_itself(self):
        # Go refuses an initializer that names its own variable, so the facts
        # naming operations are set once every operation exists.
        source = resolve_op_refs(self.area(endpoint('GET', '/messages', command='list', answer_facts=[
            {'path': 'items[]/parentId', 'ref': 'GET /messages'}])))
        self.assertIn('{Path: "items[]/parentId"}', source)
        self.assertIn('func init() {\n\tCallingGetMessages.AnswerFacts.Fields[0].Ref = &Ref{List: CallingGetMessages}\n}',
                      source)

    def test_a_route_that_is_not_exported_stops_codegen(self):
        source = self.area(endpoint('DELETE', '/gadgets/{id}', command='delete',
                                    facts={'x-webex-needs-first': {'op': 'POST /gadgets/jobs', 'same': {'path:id': 'body:id'}}}))
        with self.assertRaises(SystemExit):
            resolve_op_refs(source)

    def test_a_choice_of_lists_and_the_other_facts_reach_the_literal(self):
        source = resolve_op_refs(self.area(
            endpoint('GET', '/trunks', command='list-trunks'), endpoint('GET', '/groups', command='list-groups'),
            endpoint('GET', '/jobs/{jobId}', command='get-job'),
            endpoint('POST', '/jobs', command='start', facts={'x-webex-job': {
                'status': 'GET /jobs/{jobId}', 'id': 'id', 'state': 'status', 'done': ['DONE'], 'failed': ['FAILED']}},
                     facts_evidence={'x-webex-job': 'p'}),
            endpoint('POST', '/plans', command='create', has_body=True, body_fields=[], complex_body=True,
                     body_facts={'required': [], 'fields': [{'path': 'routeId', 'evidence': {'ref': 'p'}, 'ref': {
                         'by': 'routeType', 'lists': {'TRUNK': 'GET /trunks', 'GROUP': 'GET /groups'}}}]}),
            endpoint('PUT', '/plans/{id}/patterns', command='change', facts={'x-webex-refused': {
                'list': 'status', 'name': 'pattern', 'message': 'message'}})))
        self.assertIn('{Path: "routeId", Evidence: map[Rule]string{RuleRef: "p"}}', source)
        self.assertIn('CallingPostPlans.BodyFacts.Fields[0].Ref = &Ref{By: "routeType", Lists: map[string]*Operation{'
                      '"GROUP": CallingGetGroups, "TRUNK": CallingGetTrunks}}', source)
        self.assertIn('CallingPostJobs.Job = &Job{Status: CallingGetJobsByJobId, ID: "id", State: "status", Done: []string{"DONE"}, '
                      'Failed: []string{"FAILED"}, Evidence: "p"}', source)
        self.assertIn('Refused: &Refused{List: "status", Name: "pattern", Message: "message"}', source)
        deleted = resolve_op_refs(self.area(
            endpoint('POST', '/sites/jobs', command='start-disable'),
            endpoint('DELETE', '/sites/{siteId}', command='delete', facts={'x-webex-needs-first': {
                'op': 'POST /sites/jobs', 'same': {'path:siteId': 'body:siteId'}, 'when': 'the site has calling'}})))
        self.assertIn('CallingDeleteSitesBySiteId.NeedsFirst = &NeedsFirst{Op: CallingPostSitesJobs, '
                      'Same: map[string]string{"path:siteId": "body:siteId"}, When: "the site has calling"}', deleted)
        self.assertIn('{route{"PUT", []string{"plans", "*", "patterns"}}, "status", "pattern", "message"}',
                      generate_facts_file({}))

    def test_a_fact_of_the_wrong_shape_stops_codegen(self):
        for ep in (endpoint('GET', '/things', facts={'x-webex-list-items': {'partial': 'GET'}}),
                   # The item, status and error reads a fact promises are reads.
                   endpoint('GET', '/things', facts={'x-webex-list-items': {'partial': 'DELETE /things/{id}'}}),
                   endpoint('POST', '/jobs', facts={'x-webex-job': {'status': 'POST /jobs/{id}', 'id': 'id', 'state': 's',
                                                                    'done': ['COMPLETED']}}),
                   endpoint('POST', '/jobs', facts={'x-webex-job': {'status': 'GET /jobs/{id}', 'errors': 'DELETE /jobs/{id}',
                                                                    'id': 'id', 'state': 's', 'done': ['COMPLETED']}}),
                   endpoint('PUT', '/things/{id}', has_body=True, body_fields=[], complex_body=True,
                            body_facts={'required': [], 'fields': [{'path': 'a', 'computed': ''}]}),
                   endpoint('PUT', '/things/{id}', has_body=True, body_fields=[], complex_body=True,
                            body_facts={'required': [], 'fields': [{'path': 'a', 'omitted': ''}]}),
                   endpoint('POST', '/jobs', facts={'x-webex-job': {'status': 'GET /jobs/{id}', 'id': 'id', 'done': ['X']}}),
                   endpoint('POST', '/jobs', facts={'x-webex-job': {'status': 'GET /jobs/{id}', 'id': 'id', 'state': 's',
                                                                    'done': 'COMPLETED'}}),
                   endpoint('POST', '/jobs', facts={'x-webex-job': {'status': 'GET /jobs/{id}', 'id': 'id', 'state': 's',
                                                                    'done': ['COMPLETED'], 'failed': 'FAILED'}}),
                   endpoint('DELETE', '/things/{id}', facts={'x-webex-needs-first': {
                       'op': 'POST /x', 'same': {'path:id': 'body:id'}, 'when': ['calling']}}),
                   endpoint('DELETE', '/things/{id}', facts={'x-webex-needs-first': {'op': 'POST /x', 'same': {'id': 'body:id'}}}),
                   endpoint('GET', '/things', facts={'x-webex-refused': {'list': 'a', 'name': 'b', 'message': 'c'}}),
                   endpoint('PUT', '/things/{id}', has_body=True, body_fields=[], complex_body=True,
                            body_facts={'required': [], 'fields': [{'path': 'a', 'ref': {'lists': {}}}]}),
                   endpoint('PUT', '/things/{id}', has_body=True, body_fields=[], complex_body=True,
                            body_facts={'required': [], 'fields': [{'path': 'a', 'computed': 'sometimes'}]}),
                   endpoint('PUT', '/things/{id}', has_body=True, body_fields=[], complex_body=True,
                            body_facts={'required': ['a'], 'fields': [{'path': 'a', 'computed': 'default'}]})):
            with self.assertRaises(SystemExit, msg=ep):
                operation(ep, 'Webex Cloud Calling', 'webex', True, {})


class FieldFactsTest(unittest.TestCase):
    DOC = {'components': {'schemas': {'Code': {'type': 'object', 'properties': {
        'createdTime': {'type': 'integer', 'readOnly': True},
        'password': {'type': 'string'},
        'teamId': {'type': 'string'}}}}}}

    def test_a_computed_field_is_not_read_only(self):
        doc = copy.deepcopy(self.DOC)
        overlays.apply(doc, {'actions': [action('$.components.schemas.Code.properties.createdTime', {'x-webex-computed': 'always'})]})
        facts = openapi_spec.body_facts(doc, {'$ref': '#/components/schemas/Code'})
        self.assertIn({'path': 'createdTime', 'computed': 'always', 'evidence': {'computed': 'PR #1'}}, facts['fields'])
        self.assertEqual(openapi_spec.body_fields(doc, {'$ref': '#/components/schemas/Code'})[0],
                         [{'name': 'password', 'type': 'string'}, {'name': 'teamId', 'type': 'string'}])

    def test_a_computed_field_with_a_tested_read_only_stops_codegen(self):
        doc = copy.deepcopy(self.DOC)
        overlays.apply(doc, {'actions': [
            action('$.components.schemas.Code.properties.createdTime', {'readOnly': True}),
            action('$.components.schemas.Code.properties.createdTime', {'x-webex-computed': 'always'})]})
        with self.assertRaises(SystemExit):
            openapi_spec.body_facts(doc, {'$ref': '#/components/schemas/Code'})

    def test_field_facts_carry_their_evidence(self):
        doc = copy.deepcopy(self.DOC)
        overlays.apply(doc, {'actions': [
            action('$.components.schemas.Code.properties.password', {'writeOnly': True}),
            action('$.components.schemas.Code.properties.teamId', {'x-webex-ref': 'GET /teams', 'x-webex-read-as': 'team/id'})]})
        facts = openapi_spec.body_facts(doc, {'$ref': '#/components/schemas/Code'})
        self.assertIn({'path': 'password', 'writeOnly': True, 'evidence': {'writeOnly': 'PR #1'}}, facts['fields'])
        self.assertIn({'path': 'teamId', 'ref': 'GET /teams', 'readAs': 'team/id',
                       'evidence': {'ref': 'PR #1', 'readAs': 'PR #1'}}, facts['fields'])

    def test_an_answers_references_are_its_answer_facts(self):
        doc = copy.deepcopy(self.DOC)
        overlays.apply(doc, {'actions': [action('$.components.schemas.Code.properties.teamId', {'x-webex-ref': 'GET /teams'})]})
        op = {'responses': {'200': {'content': {'*/*': {'schema': {'type': 'object', 'properties': {
            'data': {'type': 'array', 'items': {'$ref': '#/components/schemas/Code'}}}}}}}}}
        self.assertEqual(openapi_spec.endpoint(doc, '/codes', 'get', op, {})['answer_facts'],
                         [{'path': 'data[]/teamId', 'ref': 'GET /teams', 'evidence': {'ref': 'PR #1'}}])

    def test_the_first_answer_with_a_json_schema_gives_the_answer_facts(self):
        doc = copy.deepcopy(self.DOC)
        overlays.apply(doc, {'actions': [action('$.components.schemas.Code.properties.teamId', {'x-webex-ref': 'GET /teams'})]})
        op = {'responses': {'204': {'description': 'done'}, '207': {'content': {'application/json': {'schema': {
            '$ref': '#/components/schemas/Code'}}}}}}
        self.assertEqual(openapi_spec.endpoint(doc, '/codes', 'post', op, {})['answer_facts'],
                         [{'path': 'teamId', 'ref': 'GET /teams', 'evidence': {'ref': 'PR #1'}}])

    def test_a_fact_value_of_the_wrong_type_stops_codegen(self):
        for fact in ({'x-webex-whole': 'false'}, {'x-webex-immutable': 'no'}, {'x-webex-read-as': ''},
                     {'x-webex-read-as': ['team', 'id']}):
            doc = copy.deepcopy(self.DOC)
            overlays.apply(doc, {'actions': [action('$.components.schemas.Code.properties.teamId', fact)]})
            with self.assertRaises(SystemExit, msg=fact):
                openapi_spec.body_facts(doc, {'$ref': '#/components/schemas/Code'})


class UntestedContentTypeTest(unittest.TestCase):
    def test_a_documented_type_without_a_tested_fact_is_reported(self):
        from compare_sources import untested_content_types
        patch = {'requestBody': {'content': {'application/json-patch+json': {}}}}
        doc = spec({'/a': {'patch': patch}, '/b': {'patch': patch}, '/c': {'post': {'requestBody': {'content': {
            'application/json': {}}}}}})
        overlay = {'actions': [action("$.paths['/b'].patch", {'x-webex-content-type': 'application/json'})]}
        self.assertEqual(untested_content_types(doc, overlay), ['PATCH /a: application/json-patch+json'])


class FactsFileTest(unittest.TestCase):
    def test_a_served_route_drops_v1_and_names_no_parameter(self):
        self.assertEqual(served_route('GET', '/v1/{orgId}/functions'), ('GET', ('*', 'functions')))
        self.assertEqual(served_route('POST', '/people'), ('POST', ('people',)))
        with self.assertRaises(SystemExit):
            served_route('POST', '/flows/{flowId}:publish')

    def test_known_errors_are_written_lower_case_with_no_route_first_class(self):
        source = generate_facts_file({
            'gone': {'status': 404, 'means': 'gone'},
            'static': {'status': 404, 'contains': 'No Static Resource', 'means': 'no-route'},
            'html': {'status': 403, 'startsWith': '<!DOCTYPE html', 'means': 'gone'},
        })
        self.assertIn('{Status: 403, StartsWith: "<!doctype html"}, // html', source)
        self.assertIn('{Status: 404, Contains: "no static resource", NoRoute: true}, // static', source)
        self.assertIn('{Status: 404}, // gone', source)
        with self.assertRaises(SystemExit):
            generate_facts_file({'odd': {'status': 400, 'means': 'maybe'}})


if __name__ == '__main__':
    unittest.main()
