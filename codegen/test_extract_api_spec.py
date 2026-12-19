"""Checks for merging hand-maintained supplemental collections into downloaded ones."""
import json
import os
import tempfile
import unittest

import openapi_spec
from extract_api_outline import dedup_commands
from extract_api_spec import (
    add_openapi_operations, example_list, extract_endpoint, load_collections, merge_folders,
    merge_openapi,
)


def collection(name, folders):
    return {'info': {'name': name}, 'item': [
        {'name': folder, 'item': [
            {'name': title, 'request': {'method': method, 'url': {'path': path.strip('/').split('/') + ([''] if path.endswith('/') else [])}}}
            for title, method, path in requests
        ]} for folder, requests in folders.items()
    ]}


class SupplementalCollectionTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.downloaded = os.path.join(self.dir.name, 'postman')
        self.supplemental = os.path.join(self.dir.name, 'supplemental')
        os.makedirs(self.downloaded)
        os.makedirs(self.supplemental)

    def tearDown(self):
        self.dir.cleanup()

    def write(self, folder, filename, data):
        with open(os.path.join(folder, filename), 'w') as f:
            json.dump(data, f)

    def test_supplemental_folders_join_their_collection(self):
        self.write(self.downloaded, 'cc.postman_collection.json', collection('Webex Contact Center', {
            'Site': [('List Sites', 'GET', '/organization/:orgId/site')]}))
        self.write(self.supplemental, 'ai.postman_collection.json', collection('Webex Contact Center', {
            'AI Agent': [('Export AI agent', 'GET', '/api/v1/llmagent/export/')]}))
        folders = load_collections(self.downloaded, self.supplemental)['Webex Contact Center']
        self.assertEqual([f['group'] for f in folders], ['site', 'ai-agent'])
        self.assertEqual(folders[1]['endpoints'][0]['path'], '/api/v1/llmagent/export/')

    def test_a_downloaded_route_replaces_the_supplemental_one(self):
        self.write(self.downloaded, 'cc.postman_collection.json', collection('Webex Contact Center', {
            'AI Agent': [('Export AI agent', 'GET', '/api/v1/llmagent/export')]}))
        self.write(self.supplemental, 'ai.postman_collection.json', collection('Webex Contact Center', {
            'AI Agent': [('Export AI agent', 'GET', '/api/v1/llmagent/export/'),
                         ('Publish AI agent', 'POST', '/api/v1/llmagent/makelive/')]}))
        folders = load_collections(self.downloaded, self.supplemental)['Webex Contact Center']
        paths = [e['path'] for f in folders for e in f['endpoints']]
        self.assertEqual(paths, ['/api/v1/llmagent/export', '/api/v1/llmagent/makelive/'])

    def test_supplemental_collection_needs_a_downloaded_one(self):
        self.write(self.supplemental, 'ai.postman_collection.json', collection('Webex AI Agent', {
            'AI Agent': [('Export AI agent', 'GET', '/api/v1/llmagent/export/')]}))
        with self.assertRaises(ValueError):
            load_collections(self.downloaded, self.supplemental)


class BodyExampleTest(unittest.TestCase):
    """The example body kept for a body that flags cannot give."""

    def endpoint(self, raw):
        return extract_endpoint({'name': 'Create a thing', 'request': {
            'method': 'POST', 'url': {'path': ['things']}, 'body': {'mode': 'raw', 'raw': raw}}})

    def test_a_nested_body_keeps_its_example_indented(self):
        ep = self.endpoint('{"name": "<string>", "settings": [{"name": "<string>", "value": "<string>"}]}')
        self.assertTrue(ep['complex_body'])
        self.assertEqual(ep['body_example'], json.dumps(
            {'name': '<string>', 'settings': [{'name': '<string>', 'value': '<string>'}]}, indent=2))

    def test_a_body_that_is_not_json_keeps_its_text(self):
        ep = self.endpoint('  {"name": <string>}\n')
        self.assertEqual(ep['body_example'], '{"name": <string>}')

    def test_a_flat_body_keeps_no_example(self):
        ep = self.endpoint('{"name": "<string>", "enabled": "<boolean>"}')
        self.assertFalse(ep['complex_body'])
        self.assertNotIn('body_example', ep)


class ExampleListTest(unittest.TestCase):
    """The item array and total that an endpoint's example response shows."""

    def shape(self, body, code=200):
        return example_list([{'code': code, 'body': json.dumps(body) if not isinstance(body, str) else body}])

    def test_bare_array(self):
        self.assertEqual(self.shape([{'id': 'a'}]), {'items': ''})

    def test_named_array(self):
        self.assertEqual(self.shape({'items': [{'id': 'a'}], 'notFoundIds': []}), {'items': 'items'})
        self.assertEqual(self.shape({'trunks': [{'id': 'a'}]}), {'items': 'trunks'})

    def test_page_count(self):
        self.assertEqual(self.shape({'data': [], 'meta': {'page': 0, 'totalPages': 3}}),
                         {'items': 'data', 'totalPages': 'meta.totalPages'})
        self.assertEqual(self.shape({'data': [], 'pageInfo': {'totalPages': 3}}),
                         {'items': 'data', 'totalPages': 'pageInfo.totalPages'})

    def test_placeholder_totals(self):
        self.assertEqual(self.shape({'campaigns': [], 'pagination': {'page': '<integer>', 'totalPages': '<integer>'}}),
                         {'items': 'campaigns', 'totalPages': 'pagination.totalPages'})
        self.assertEqual(self.shape({'resources': [], 'totalResources': '<long>'}),
                         {'items': 'resources', 'totalItems': 'totalResources'})

    def test_item_count(self):
        self.assertEqual(self.shape({'schemas': ['urn'], 'totalResults': 2, 'Resources': []}),
                         {'items': 'Resources', 'totalItems': 'totalResults'})
        self.assertEqual(self.shape({'resources': [], 'totalResources': 9}),
                         {'items': 'resources', 'totalItems': 'totalResources'})
        self.assertEqual(self.shape({'objects': [], 'meta': {'total_count': 9}}),
                         {'items': 'objects', 'totalItems': 'meta.total_count'})

    def test_no_list(self):
        self.assertIsNone(self.shape({'id': 'a', 'name': 'b'}))
        self.assertIsNone(self.shape({'a': [], 'b': []}))
        self.assertIsNone(self.shape('not json'))
        self.assertIsNone(example_list([]))

    def test_first_success_example_is_used(self):
        self.assertEqual(example_list([{'code': 400, 'body': '{"errors": []}'},
                                       {'code': 200, 'body': '{"items": []}'}]), {'items': 'items'})


def spec(paths, schemas=None):
    return {'openapi': '3.0.0', 'paths': paths, 'components': {'schemas': schemas or {}}}


def postman_endpoint(method, path, command, query=(), body=None):
    return {'original_name': command, 'command': command, 'aliases': [], 'method': method, 'path': path,
            'version': 0, 'path_params': [{'name': s.split('}')[0], 'description': ''} for s in path.split('{')[1:]],
            'query_params': [{'name': q, 'description': ''} for q in query],
            'body_fields': body or [], 'complex_body': False, 'has_body': body is not None,
            'description': '', 'scopes': [], 'response_code': 200, 'example_list': None, 'extra_headers': []}


class OpenAPIMergeTest(unittest.TestCase):
    """How a route both sources have takes its request from OpenAPI."""

    def test_openapi_adds_and_describes_without_removing_or_retyping(self):
        pm = postman_endpoint('PUT', '/things/{thingId}', 'update', query=['legacy'],
                              body=[{'name': 'name', 'type': 'string'}, {'name': 'count', 'type': 'string'}])
        doc = spec({'/things/{thingId}': {'put': {
            'description': 'Updates a thing.',
            'parameters': [{'name': 'thingId', 'in': 'path', 'description': 'The thing.'},
                           {'name': 'orgId', 'in': 'query', 'description': 'The org.'},
                           {'name': 'thingDTO', 'in': 'query', 'schema': {'type': 'object'}}],
            'requestBody': {'content': {'application/json': {'schema': {'type': 'object', 'properties': {
                'name': {'type': 'string'}, 'count': {'type': 'integer'}, 'enabled': {'type': 'boolean'}}}}}},
            'x-webex-body-in-query': 'thingDTO',
        }}})
        additions, tags = merge_openapi('Webex Cloud Calling', [{'endpoints': [pm]}], doc)
        self.assertEqual(additions, [])
        self.assertEqual(pm['description'], 'Updates a thing.')
        self.assertEqual(pm['path_params'][0]['description'], 'The thing.')
        self.assertEqual([q['name'] for q in pm['query_params']], ['legacy', 'orgId'])
        self.assertEqual(pm['body_fields'], [{'name': 'name', 'type': 'string'}, {'name': 'count', 'type': 'string'},
                                             {'name': 'enabled', 'type': 'bool'}])

    def test_an_object_query_parameter_without_a_fact_stops_codegen(self):
        doc = spec({'/things': {'post': {'parameters': [{'name': 'thingDTO', 'in': 'query', 'schema': {'type': 'object'}}]}}})
        with self.assertRaisesRegex(SystemExit, 'x-webex-body-in-query'):
            merge_openapi('Webex Contact Center', [{'endpoints': []}], doc)

    def test_contact_center_adds_no_other_version_of_a_route(self):
        pm = postman_endpoint('GET', '/organization/{orgid}/v2/team', 'list')
        pm['version'] = 2
        doc = spec({'/organization/{orgid}/team': {'get': {}},
                    '/organization/{orgid}/team/{id}': {'patch': {}}})
        additions, _ = merge_openapi('Webex Contact Center', [{'endpoints': [pm]}], doc)
        self.assertEqual([(e['method'], e['path']) for _, e in additions], [('PATCH', '/organization/{orgid}/team/{id}')])

    def test_contact_center_adds_one_version_of_a_route_only_openapi_has(self):
        doc = spec({'/organization/{orgid}/v1/spaces': {'get': {}},
                    '/organization/{orgid}/v2/spaces': {'get': {}},
                    '/organization/{orgid}/rooms': {'get': {}}})
        additions, _ = merge_openapi('Webex Contact Center', [{'endpoints': []}], doc)
        self.assertEqual([e['path'] for _, e in additions],
                         ['/organization/{orgid}/v2/spaces', '/organization/{orgid}/rooms'])

    def test_a_form_upload_records_its_form_on_the_route(self):
        pm = postman_endpoint('POST', '/things/{thingId}/upload', 'upload')
        doc = spec({'/things/{thingId}/upload': {'post': {'requestBody': {'content': {
            'multipart/form-data': {'schema': {'type': 'object', 'properties': {'file': {'type': 'string', 'format': 'binary'}}}}}}}}})
        merge_openapi('Webex Cloud Calling', [{'endpoints': [pm]}], doc)
        self.assertTrue(pm['form'])


class OpenAPIEndpointTest(unittest.TestCase):
    """What an endpoint read from an OpenAPI operation says about its request."""

    def endpoint(self, op):
        return next(ep for _, ep in openapi_spec.operations(spec({'/things': {'post': op}})))

    def test_a_composed_body_example_keeps_the_objects_own_fields_and_the_first_choices(self):
        props = {'name': {'type': 'string'}, 'tags': {'type': 'array', 'items': {'type': 'object', 'properties': {}}}}
        # The first choice's tags only constrain the object's own.
        for key, first, extra in (('oneOf', {'properties': {'tags': {'maxItems': 0}, 'weekly': {'type': 'object', 'properties': {
                                      'monday': {'type': 'boolean'}}}}}, {'weekly': {'monday': '<boolean>'}}),
                                  ('anyOf', {'type': 'string'}, {})):
            with self.subTest(key=key):
                ep = self.endpoint({'requestBody': {'content': {'application/json': {'schema': {
                    'type': 'object', 'properties': props, key: [first, {'required': ['name']}]}}}}})
                self.assertEqual(json.loads(ep['body_example']), {'name': '<string>', 'tags': [{}], **extra})

    def test_a_choice_inside_an_all_of_member_is_shown_too(self):
        doc = spec({'/things': {'post': {'requestBody': {'content': {'application/json': {'schema': {
            'type': 'object', 'properties': {'recurrence': {'type': 'object', 'allOf': [{'$ref': '#/components/schemas/R'}]}}}}}}}}},
            {'R': {'type': 'object', 'properties': {'forever': {'type': 'boolean'}},
                   'oneOf': [{'properties': {'weekly': {'type': 'string'}}}, {'properties': {'yearly': {'type': 'string'}}}]}})
        ep = next(ep for _, ep in openapi_spec.operations(doc))
        self.assertEqual(json.loads(ep['body_example']), {'recurrence': {'forever': '<boolean>', 'weekly': '<string>'}})

    def test_a_body_that_is_a_choice_of_objects_has_the_fields_every_choice_shares(self):
        def body(*choices):
            return self.endpoint({'requestBody': {'content': {'application/json': {'schema': {
                'type': 'object', 'oneOf': [{'type': 'object', 'properties': c} for c in choices]}}}}})
        text, word = {'type': 'string'}, {'type': 'string', 'enum': ['A']}
        same = body({'level': word, 'id': text}, {'level': {'type': 'string', 'enum': ['B']}, 'id': text})
        self.assertEqual((same['body_fields'], same['complex_body']),
                         ([{'name': 'level', 'type': 'string'}, {'name': 'id', 'type': 'string'}], False))
        self.assertNotIn('body_example', same)
        more = body({'name': text, 'count': {'type': 'integer'}, 'content': text}, {'name': text, 'count': text, 'url': text})
        self.assertEqual((more['body_fields'], more['complex_body']), ([{'name': 'name', 'type': 'string'}], True))
        self.assertEqual(json.loads(more['body_example']), {'name': '<string>', 'count': '<integer>', 'content': '<string>'})

    def test_a_composition_of_other_schemas_shows_the_first(self):
        ep = self.endpoint({'requestBody': {'content': {'application/json': {'schema': {'oneOf': [
            {'type': 'object', 'properties': {'a': {'type': 'array', 'items': {'type': 'string'}}}},
            {'type': 'object', 'properties': {'b': {'type': 'string'}}}]}}}}})
        self.assertEqual(json.loads(ep['body_example']), {'a': ['<string>']})

    def test_a_response_of_only_other_types_than_json_accepts_those_types_and_json(self):
        for content, accept in ((['application/octet-stream'], 'application/octet-stream, application/json'),
                                (['text/plain', 'text/csv'], 'text/plain, text/csv, application/json'),
                                (['application/json'], None), (['*/*'], None),
                                (['application/json', 'text/csv'], None), ([], None)):
            with self.subTest(content=content):
                ep = self.endpoint({'responses': {'200': {'content': {t: {} for t in content}}, '400': {
                    'content': {'application/json': {}}}}})
                self.assertEqual(ep.get('accept'), accept)

    def test_only_a_body_that_is_only_a_form_is_marked(self):
        form = {'schema': {'type': 'object', 'properties': {'file': {'type': 'string', 'format': 'binary'}}}}
        self.assertTrue(self.endpoint({'requestBody': {'content': {'multipart/form-data': form}}})['form'])
        both = self.endpoint({'requestBody': {'content': {'application/json': form, 'multipart/form-data': form}}})
        self.assertNotIn('form', both)


class OpenAPIAdditionsTest(unittest.TestCase):
    """Where an operation only OpenAPI has goes, and what it is called."""

    def folders(self):
        return [
            {'group': 'call-controls', 'original_folders': ['Call Controls'], 'aliases': [], 'endpoints': [
                postman_endpoint('POST', '/telephony/calls/hold', 'hold')]},
            {'group': 'call-controls-for-me', 'original_folders': [], 'aliases': [], 'endpoints': [
                postman_endpoint('POST', '/telephony/calls/members/me/dial', 'dial')]},
            {'group': 'voicemail', 'original_folders': ['Voice Messages'], 'aliases': [], 'endpoints': [
                postman_endpoint('GET', '/telephony/voiceMessages', 'list-messages')]},
        ]

    def add(self, folders, operations, tags=None):
        additions = [(tag, postman_endpoint(method, path, summary)) for tag, method, path, summary in operations]
        add_openapi_operations('Webex Cloud Calling', folders, additions, tags or {})
        return {(f['group'], e['command']): (e['method'], e['path']) for f in folders for e in f['endpoints']}

    def test_names_never_replace_existing_ones(self):
        commands = self.add(self.folders(), [
            ('Call Controls', 'POST', '/telephony/calls/members/{memberId}/hold', 'Hold'),
            ('Voice Messages', 'GET', '/telephony/voiceMessages/members/me/voiceMessages', 'List Messages'),
            ('Voice Messages', 'GET', '/telephony/voiceMessages/other', 'List Messages'),
        ], tags={'GET /telephony/voiceMessages': 'Voice Messages'})
        self.assertEqual(commands[('call-controls', 'hold')], ('POST', '/telephony/calls/hold'))
        self.assertEqual(commands[('call-controls', 'hold-member-id')][1], '/telephony/calls/members/{memberId}/hold')
        self.assertEqual(commands[('voicemail', 'list-messages-me')][1], '/telephony/voiceMessages/members/me/voiceMessages')
        self.assertEqual(commands[('voicemail', 'list-messages-2')][1], '/telephony/voiceMessages/other')

    def test_a_path_prefix_places_the_users_own_call_controls(self):
        commands = self.add(self.folders(), [('Call Controls', 'POST', '/telephony/calls/members/me/hold', 'Hold')])
        self.assertEqual(commands[('call-controls-for-me', 'hold')][1], '/telephony/calls/members/me/hold')

    def test_a_new_tag_is_a_new_group_and_a_known_route_is_not_added(self):
        folders = self.folders()
        commands = self.add(folders, [('Webhook Interest Registrations', 'GET', '/telephony/webhookInterestRegistrations', 'Get'),
                                      ('Call Controls', 'POST', '/telephony/calls/hold', 'Hold')])
        self.assertIn(('webhook-interest-registrations', 'get'), commands)
        self.assertEqual(len(folders[0]['endpoints']), 1)

    def test_an_untagged_operation_no_route_resembles_is_a_group_of_its_first_segment(self):
        folders = self.folders()
        commands = self.add(folders, [('', 'GET', '/brandnew/{id}', 'Get Brand New')])
        self.assertEqual(commands[('brandnew', 'get-brand')], ('GET', '/brandnew/{id}'))

    def test_a_redundant_id_name_is_shortened(self):
        commands = self.add(self.folders(), [('Voice Messages', 'PATCH', '/telephony/voiceMessages/{id}',
                                              'Partially update Voicemail by ID')],
                            tags={'GET /telephony/voiceMessages': 'Voice Messages'})
        self.assertEqual(commands[('voicemail', 'patch')], ('PATCH', '/telephony/voiceMessages/{id}'))


class DedupCommandsTest(unittest.TestCase):
    def names(self, commands):
        return [e['command'] for e in dedup_commands([{'command': c} for c in commands])]

    def test_a_repeated_name_gets_a_number(self):
        self.assertEqual(self.names(['get', 'get', 'get']), ['get', 'get-2', 'get-3'])

    def test_the_number_given_is_never_a_name_in_use(self):
        # Two merged folders that both list "get" and "get-2".
        self.assertEqual(self.names(['get', 'get-2', 'get', 'get-2']), ['get', 'get-2', 'get-3', 'get-2-2'])


class MergeFoldersTest(unittest.TestCase):
    def endpoint(self, command, path='/a', **extra):
        ep = {'original_name': command, 'command': command, 'method': 'GET', 'path': path,
              'path_params': [], 'query_params': [], 'extra_headers': [], 'body_fields': [],
              'has_body': False, 'complex_body': False, 'description': '', 'scopes': [],
              'example_list': None}
        ep.update(extra)
        return ep

    def merge(self, *folders):
        return merge_folders([{'original_folder': f'F{i}', 'group': 'g', 'endpoints': eps}
                              for i, eps in enumerate(folders)])[0]['endpoints']

    def test_listings_of_one_request_become_one_command_with_the_fuller_documentation(self):
        first = self.endpoint('get', description='Get.', scopes=['a:read'],
                              query_params=[{'name': 'max', 'description': ''}])
        second = self.endpoint('get-thing', description='Get the thing, with details.', scopes=['b:read'],
                               query_params=[{'name': 'max', 'description': 'Most items to return.'}])
        [ep] = self.merge([first], [second])
        self.assertEqual(ep['command'], 'get')
        self.assertEqual(ep['description'], 'Get the thing, with details.')
        self.assertEqual(ep['scopes'], ['a:read', 'b:read'])
        self.assertEqual(ep['query_params'], [{'name': 'max', 'description': 'Most items to return.'}])

    def test_listings_of_one_route_that_send_different_requests_stay_apart(self):
        variants = [{'query_params': [{'name': 'max', 'description': ''}]},
                    {'extra_headers': [{'name': 'X-Trace', 'description': ''}]},
                    {'body_fields': [{'name': 'n', 'type': 'int'}], 'has_body': True},
                    {'body_example': '{"a": 1}', 'complex_body': True, 'has_body': True}]
        for extra in variants:
            with self.subTest(extra=extra):
                names = [e['command'] for e in self.merge([self.endpoint('get')], [self.endpoint('get', **extra)])]
                self.assertEqual(names, ['get', 'get-2'])

    def test_body_examples_are_compared_by_their_fields_not_their_values(self):
        def put(command, example):
            return self.endpoint(command, method='PUT', has_body=True, complex_body=True, body_example=example)
        same = self.merge([put('set', '{"tags": [{"action": "ADD"}]}')], [put('set', '{"tags": [{"action": "DELETE"}]}')])
        self.assertEqual([e['command'] for e in same], ['set'])
        more = self.merge([put('set', '{"tags": [{"action": "ADD"}]}')], [put('set', '{"tags": [{"action": "ADD", "value": "x"}]}')])
        self.assertEqual([e['command'] for e in more], ['set', 'set-2'])

    def test_a_missing_list_example_is_taken_from_the_other_listing(self):
        [ep] = self.merge([self.endpoint('list')], [self.endpoint('list', example_list={'items': 'devices'})])
        self.assertEqual(ep['example_list'], {'items': 'devices'})
        names = [e['command'] for e in self.merge([self.endpoint('list', example_list={'items': 'a'})],
                                                  [self.endpoint('list', example_list={'items': 'b'})])]
        self.assertEqual(names, ['list', 'list-2'])

    def test_a_body_field_of_another_type_is_another_request(self):
        names = [e['command'] for e in self.merge(
            [self.endpoint('set', body_fields=[{'name': 'n', 'type': 'int'}], has_body=True)],
            [self.endpoint('set', body_fields=[{'name': 'n', 'type': 'string'}], has_body=True)])]
        self.assertEqual(names, ['set', 'set-2'])

    def test_a_collapsed_listing_leaves_no_gap_in_the_numbers(self):
        names = [e['command'] for e in self.merge(
            [self.endpoint('get'), self.endpoint('get')], [self.endpoint('get', path='/b')])]
        self.assertEqual(names, ['get', 'get-2'])


if __name__ == '__main__':
    unittest.main()
