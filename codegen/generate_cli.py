#!/usr/bin/env python3
"""Generate the Webex API operation table from api_spec.json.

Reads the enriched API spec and writes one sdk/webexops/zz_<area>.go file per
collection, plus zz_areas.go, which lists them. internal/apicmd builds the CLI's
commands from the table. It also writes pkg/webexops/zz_forward.go, which keeps
the import path of releases before v0.19.0 working, and sdk/webexapi/zz_facts.go,
the facts from codegen/overlays that webexapi acts on for every request.
"""

import json
import os
import re
import subprocess
import overlays
import paging
from naming_overrides import GROUP_ALIASES, GROUP_DESCRIPTIONS
from openapi_spec import SPEC_FILES, route_key

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CLI_DIR = os.path.dirname(SCRIPT_DIR)  # repo root (parent of codegen/)
SPEC_PATH = os.path.join(SCRIPT_DIR, "api_spec.json")
# Every exported operation name and the route it was given to; see operation_ids.
# Entries are only ever added.
NAMES_PATH = os.path.join(SCRIPT_DIR, "operation_names.json")
OPS_DIR = os.path.join(CLI_DIR, "sdk", "webexops")
FORWARD_PATH = os.path.join(CLI_DIR, "pkg", "webexops", "zz_forward.go")
FACTS_PATH = os.path.join(CLI_DIR, "sdk", "webexapi", "zz_facts.go")

# Collection name → (CLI area, default host, is_calling)
COLLECTIONS = {
    "Webex Cloud Calling": ("calling", "webex", True),
    "Webex Contact Center": ("cc", "cc", False),
    "Webex Admin":          ("admin", "webex", True),
    "Webex Device":         ("device", "webex", True),
    "Webex Meetings":       ("meetings", "webex", True),
    "Webex Messaging":      ("messaging", "webex", True),
}

# webexops host constants, by the host names used here.
HOSTS_GO = {
    'webex': 'HostWebex', 'identity': 'HostIdentity', 'analytics': 'HostAnalytics',
    'analytics-calling': 'HostAnalyticsCalling', 'cc': 'HostCC', 'ai-agent': 'HostAIAgent',
}

# Endpoints served from a different host than the rest of their collection.
# The Postman collections use "{{baseUrl}}" for every request, so the real host
# is not in the source data and has to be recorded here.
# Collection name → URL path prefix → host.
BASE_URL_OVERRIDES = {
    "Webex Cloud Calling": {
        "/v1/analytics/": "analytics",
        # Detailed Call History (CDR) — region-specific analytics FQDN.
        "/cdr_feed": "analytics-calling",
        "/cdr_stream": "analytics-calling",
    },
    "Webex Admin": {
        # Analytics reports. These paths already include /v1, so the host
        # deliberately has no version segment.
        "/v1/analytics/": "analytics",
        # SCIM and archived users are served without the /v1 segment.
        "/identity/scim/": "identity",
        "/identity/organizations/{orgId}/v1/": "identity",
    },
    "Webex Contact Center": {
        # AI Agent Studio, from codegen/supplemental.
        "/api/": "ai-agent",
    },
}

# Routes whose responses carry AI agent runtime tokens, which are credentials
# and must not reach the terminal or an agent transcript.
# Collection name → URL path prefixes.
REDACTED_ROUTES = {
    "Webex Contact Center": ("/api/",),
}

# Routes on APIs that Cisco neither documents nor supports. The CLI cautions
# about them in --help and once when run.
# Collection name → URL path prefixes.
PRIVATE_API_ROUTES = {
    "Webex Contact Center": ("/api/",),
}

# AI Agent Studio selects the agent of a v1 call by the agent's runtime token.
# The CLI looks the token up from --agent-id, so users never pass or see it.
AGENT_TOKEN_HEADER = 'bot-access-token'


def redacts_secrets(collection_name, path):
    return any(path.startswith(p) for p in REDACTED_ROUTES.get(collection_name, ()))


def is_private_api(collection_name, path):
    return any(path.startswith(p) for p in PRIVATE_API_ROUTES.get(collection_name, ()))


def uses_agent_token(ep):
    return any(h['name'] == AGENT_TOKEN_HEADER for h in ep.get('extra_headers', []))


def resolve_base_url(collection_name, path, default):
    """Return the host of an endpoint (longest prefix wins)."""
    overrides = BASE_URL_OVERRIDES.get(collection_name, {})
    match = ""
    for prefix in overrides:
        if path.startswith(prefix) and len(prefix) > len(match):
            match = prefix
    return overrides[match] if match else default


# How each org ID parameter is sent: 'uuid' is converted to the org UUID, and
# 'webex' is sent as given, which is the base64 Webex org ID. Collection name →
# parameter name → form. A parameter whose name looks like an org ID and that is
# not listed stops codegen, because sending the wrong form fails only at run time.
ORG_ID_FORMS = {
    "Webex Contact Center": {"orgId": "uuid", "orgid": "uuid", "organizationId": "uuid", "X-ORGANIZATION-ID": "uuid"},
    "Webex Meetings": {"orgId": "webex", "sessionOrgId": "uuid"},
    "Webex Admin": {"orgId": "webex", "personOrgId": "webex", "onBehalfOfSubPartnerOrgId": "webex"},
    "Webex Cloud Calling": {"orgId": "webex", "organizationId": "webex", "onBehalfOfSubPartnerOrgId": "webex"},
    "Webex Device": {"orgId": "webex"},
    "Webex Messaging": {"orgId": "webex", "organizationId": "webex"},
}

ORG_ID_NAME = re.compile(r'(?i)org(anization)?[-_]?id')

# Routes that take the org UUID as orgId in any collection. The contacts note in
# the Postman collection reads "orgId used in path are the org UUIDs".
UUID_ORG_ROUTE_PREFIXES = ('/identity/scim/', '/identity/organizations/')
UUID_ORG_ROUTE_PART = '/contacts/organizations/'


def takes_org_uuid(collection_name, path, name):
    """Whether a parameter takes the org UUID. Raises ValueError for an org ID
    parameter that ORG_ID_FORMS does not list."""
    if not ORG_ID_NAME.search(name):
        return False
    if name == 'orgId' and (path.startswith(UUID_ORG_ROUTE_PREFIXES) or UUID_ORG_ROUTE_PART in path):
        return True
    form = ORG_ID_FORMS.get(collection_name, {}).get(name)
    if form is None:
        raise ValueError(f'{collection_name} {path}: org ID parameter {name} has no form; '
                         'add it to ORG_ID_FORMS in codegen/generate_cli.py')
    return form == 'uuid'


# Path params that are always the same value — fixed instead of given by a flag.
HARDCODED_PATH_PARAMS = {
    "projectId": "5e5c9ad6d61f870d6d778c1b",
}

# Groups left out of the table — hand-written replacements exist (custom_*.go).
SKIP_GROUPS = {
    "Webex Contact Center": {"search"},
}

# Per-command skip list, keyed by collection → group → set of command names.
# Each is replaced by a hand-written custom_*.go implementation in the area's
# command package. Uploads that are only a form of files and JSON are described
# by UPLOADS instead, and keep their generated commands.
SKIP_COMMANDS = {
    # Same JSON flags, but files may require a multipart upload.
    # Replaced by: cmd/messaging/custom_messages.go
    "Webex Messaging": {"messages": {"create"}},
    "Webex Cloud Calling": {
        # Replaced by: cmd/calling/custom_announcements.go
        "announcement-repository": {
            "upload-binary-greeting",       # POST org-level announcement (create)
            "upload-binary-greeting-location",  # POST location-level announcement (create)
            "update-binary-greeting",       # PUT org-level announcement (update)
            "update-binary-greeting-location",  # PUT location-level announcement (update)
        },
        # Replaced by: cmd/calling/custom_voicemail_greetings.go
        "user-call": {
            "update-intercept-greeting-person",           # call intercept announcement
            "update-busy-voicemail-greeting-person",      # busy voicemail greeting
            "update-no-answer-voicemail-greeting-person",  # no-answer voicemail greeting
        },
        # Replaced by: cmd/calling/custom_voicemail_greetings.go
        "call-settings-for-me": {
            "upload-voicemail-busy-greeting",      # self busy voicemail greeting
            "upload-voicemail-no-answer-greeting",  # self no-answer voicemail greeting
        },
        # Replaced by: cmd/calling/custom_voicemail_greetings.go
        "virtual-line-call": {
            "update-intercept-greeting",          # call intercept announcement
            "update-busy-voicemail-greeting",     # busy voicemail greeting
            "update-no-answer-voicemail-greeting",  # no-answer voicemail greeting
        },
        # Replaced by: cmd/calling/custom_voicemail_greetings.go
        "workspace-call": {
            "upload-intercept-announcement-file",     # call intercept announcement
            "update-busy-voicemail-greeting-place",   # busy voicemail greeting
            "update-no-answer-voicemail-greeting-place",  # no-answer voicemail greeting
        },
    },
}

# Multipart forms, by route. The collections describe these bodies only in words,
# if at all, so each form here was measured against a live organization. Parts are
# listed in the order they are sent; a JSON part is read from --body or --body-file.
_BACKGROUND_IMAGE_FORM = [
    {'name': 'file', 'kind': 'PartFile', 'flag': 'file', 'required': True,
     'usage': 'Path to the image: a .jpeg or .png file of at most 625 KB'},
    {'name': 'fileName', 'kind': 'PartFileName', 'flag': 'file-name',
     'usage': "Name of the image in Webex (default: the file's name)"},
]
_CHANNEL_FORM = [
    {'name': 'logoFileInfo', 'kind': 'PartJSON', 'required': True,
     'usage': 'The channel as JSON, sent as the form part logoFileInfo'},
    {'name': 'logoFile', 'kind': 'PartFile', 'flag': 'logo-file',
     'usage': 'Path to the logo, a 20x20 pixel image, for a channel whose logoType is LOGO_URL'},
]
_GREETING_FORM = [
    {'name': 'file', 'kind': 'PartFile', 'flag': 'file', 'required': True,
     'usage': 'Path to the greeting, a .wav file'},
]
UPLOADS = {
    ("Webex Contact Center", "POST", "/flow-store/{orgId}/project/{projectId}/flows:import"): [
        {'name': 'file', 'kind': 'PartFile', 'flag': 'file', 'required': True,
         'usage': 'Path to the flow in the legacy format, as flow export-legacy writes it'},
    ],
    ("Webex Contact Center", "POST", "/v1/{orgId}/functions:import"): [
        {'name': 'file', 'kind': 'PartFile', 'flag': 'file', 'required': True,
         'usage': 'Path to the function, as functions export writes it'},
    ],
    ("Webex Contact Center", "POST", "/organization/{orgid}/channel"): _CHANNEL_FORM,
    ("Webex Contact Center", "PUT", "/organization/{orgid}/channel/{id}"): _CHANNEL_FORM,
    ("Webex Cloud Calling", "POST", "/telephony/config/devices/{deviceId}/actions/backgroundImageUpload/invoke"):
        _BACKGROUND_IMAGE_FORM,
    ("Webex Device", "POST", "/telephony/config/devices/{deviceId}/actions/backgroundImageUpload/invoke"):
        _BACKGROUND_IMAGE_FORM,
    ("Webex Cloud Calling", "POST", "/telephony/config/knowledgeBases/{knowledgeBaseId}/documents/actions/upload/invoke"): [
        {'name': 'file', 'kind': 'PartFile', 'flag': 'file', 'required': True,
         'usage': 'Path to the document: a .pdf, .txt, .docx, .xlsx, .xls or .csv file of at most 10 MB'},
    ],
    ("Webex Cloud Calling", "POST",
     "/telephony/config/locations/{locationId}/autoAttendants/{autoAttendantId}/voicemail/actions/uploadNoAnswerGreeting/invoke"):
        _GREETING_FORM,
    ("Webex Cloud Calling", "POST",
     "/telephony/config/locations/{locationId}/queues/{queueId}/voicemail/actions/uploadNoAnswerGreeting/invoke"):
        _GREETING_FORM,
    ("Webex Cloud Calling", "POST",
     "/telephony/config/locations/{locationId}/huntGroups/{huntGroupId}/voicemail/actions/uploadNoAnswerGreeting/invoke"):
        _GREETING_FORM,
    # AI Agent Studio, from codegen/supplemental.
    ("Webex Contact Center", "POST", "/api/v1/kbDocuments/upload/"): [
        {'name': 'file', 'kind': 'PartFile', 'flag': 'file', 'required': True,
         'usage': 'Path to the document to add to the knowledge base'},
        {'name': 'kb_id', 'kind': 'PartText', 'flag': 'kb-id', 'required': True,
         'usage': 'Knowledge base ID'},
    ],
}

# The UPLOADS routes the collections still list, so codegen can name the others.
UPLOADS_USED = set()

# Routes whose body OpenAPI gives only as a multipart form, with no UPLOADS entry
# or handwritten command, so their commands cannot send it.
UNDESCRIBED_FORMS = []


def part_example(ep, part):
    """A JSON form part's value in the endpoint's example body, indented as
    body_example is; '' when the example does not give it. The collections show
    a form as one JSON object with a field per part."""
    if part['kind'] != 'PartJSON' or not ep.get('body_example'):
        return ''
    try:
        example = json.loads(ep['body_example'])
    except json.JSONDecodeError:
        return ''
    if not isinstance(example, dict) or part['name'] not in example:
        return ''
    return json.dumps(example[part['name']], indent=2, ensure_ascii=False)


def camel_to_kebab(name):
    """Convert camelCase to kebab-case."""
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1-\2', name)
    return s.lower()


def kebab_to_camel(name):
    """Convert kebab-case to camelCase."""
    parts = name.split('-')
    return parts[0] + ''.join(p.capitalize() for p in parts[1:])


def kebab_to_go_var(name):
    """The key that decides which flags share a value: two parameters whose
    names give the same key share the first one's flag."""
    parts = name.split('-')
    var = parts[0] + ''.join(p.capitalize() for p in parts[1:])
    if var in ('type', 'range', 'map', 'func', 'var', 'return', 'select',
               'default', 'switch', 'case', 'break', 'continue', 'interface',
               'package', 'import', 'go', 'defer', 'chan', 'struct'):
        var += 'Val'
    return var


def kebab_to_pascal(name):
    """Convert kebab-case to PascalCase."""
    return ''.join(p.capitalize() for p in name.split('-'))


def go_string(s):
    """A Go double-quoted string literal."""
    # Go refuses a byte order mark anywhere in a source file but its start.
    return json.dumps(s, ensure_ascii=False).replace('﻿', '\\ufeff')


def go_identifier(*names):
    """A Go exported identifier from kebab-case names."""
    words = []
    for name in names:
        words.extend(w for w in re.split(r'[^A-Za-z0-9]+', name) if w)
    return ''.join(w[0].upper() + w[1:] for w in words)


# Path parameters whose values are several segments, by route. Webex refuses an
# escaped slash (%2F) in the path with 400 before reading the request.
PATH_PARAMS_WITH_SLASHES = {
    '/telephony/config/media/urls/{s3Path}': {'s3Path'},
}

# CC API paths where --from/--to expect epoch milliseconds (not ISO 8601).
EPOCH_MS_PATHS = {
    "/v1/queues/statistics",
    "/v1/agents/statistics",
    "/v1/agents/activities",
    "/v1/tasks",
}

# Paging families by host; every other host pages as the main Webex APIs do.
PAGING_FAMILY = {'cc': 'cc', 'ai-agent': 'aiagent'}
PAGING_MODES_GO = {'single': 'webexapi.Single', 'link': 'webexapi.Link', 'pages': 'webexapi.Pages', 'offset': 'webexapi.Offset'}
# Field order of the generated webexapi.Paging literal.
PAGING_FIELDS_GO = (('page', 'Page'), ('start', 'Start'), ('first', 'First'), ('size', 'Size'), ('pageSize', 'PageSize'),
                    ('items', 'Items'), ('omitEmpty', 'OmitEmpty'), ('totalPages', 'TotalPages'),
                    ('totalItems', 'TotalItems'), ('linkQueryOnly', 'LinkQueryOnly'), ('query', 'Query'),
                    ('notFoundEnds', 'NotFoundEnds'))
UNPAGED_LISTS = []
PAGED_ENDPOINTS = []


def paging_literal(ep, host, overrides):
    """The webexapi.Paging literal a list is read with, or None when it is not a
    list or its item field is unknown."""
    family = PAGING_FAMILY.get(host, 'webex')
    PAGED_ENDPOINTS.append((ep, family))
    spec = paging.paging(ep, family, overrides)
    if spec is None:
        return None
    if spec.get('items') is None:
        UNPAGED_LISTS.append(f"{ep['method']} {ep['path']}")
        return None
    fields = [f"Mode: {PAGING_MODES_GO[spec['mode']]}"]
    for key, name in PAGING_FIELDS_GO:
        value = spec.get(key)
        if value in (None, '', 0, False, {}):
            continue
        if value is True:
            fields.append(f'{name}: true')
        elif isinstance(value, int):
            fields.append(f'{name}: {value}')
        elif isinstance(value, dict):
            pairs = ', '.join(f'{go_string(k)}: {go_string(v)}' for k, v in value.items())
            fields.append(f'{name}: map[string]string{{{pairs}}}')
        else:
            fields.append(f'{name}: {go_string(value)}')
    return '&webexapi.Paging{' + ', '.join(fields) + '}'


def operation(ep, collection_name, host, is_calling, paging_overrides=None):
    """The operation-table entry for one endpoint, as a dict."""
    path = ep['path']
    path_params = ep.get('path_params', [])
    query_params = ep.get('query_params', [])
    body_fields = ep.get('body_fields', [])
    complex_body = ep.get('complex_body', False)
    method = ep['method']

    # The org parameter of Contact Center and contacts routes has the flag --orgid,
    # which the CLI fills with the UUID; the parameter keeps its API name. Identity
    # routes keep --org-id, filled with the base64 ID, and convert it.
    needs_uuid_orgid = not is_calling or UUID_ORG_ROUTE_PART in path
    if needs_uuid_orgid:
        for p in path_params + query_params:
            if p['name'] == 'orgId':
                p['_api_name'] = 'orgId'
                p['name'] = 'orgid'

    # Parameters whose names give the same key share the first one's flag.
    flags = {}

    def flag_for(name, flag):
        key = kebab_to_go_var(camel_to_kebab(name))
        return flags.setdefault(key, flag)

    def org_uuid(p):
        return takes_org_uuid(collection_name, path, p.get('_api_name', p['name']))

    params = []
    for p in path_params:
        if p['name'] in HARDCODED_PATH_PARAMS:
            params.append({'name': p['name'], 'in': 'InPath', 'value': HARDCODED_PATH_PARAMS[p['name']]})
            continue
        params.append({
            'name': p.get('_api_name', p['name']), 'in': 'InPath', 'flag': flag_for(p['name'], camel_to_kebab(p['name'])),
            'usage': p.get('description', ''), 'required': True, 'orgUUID': org_uuid(p),
            'slashes': p['name'] in PATH_PARAMS_WITH_SLASHES.get(path, ()),
        })
    for p in query_params:
        params.append({
            'name': p.get('_api_name', p['name']), 'in': 'InQuery',
            'flag': flag_for(p['name'], camel_to_kebab(p['name'])), 'usage': p.get('description', ''),
            'orgUUID': org_uuid(p),
        })
    for h in ep.get('extra_headers', []):
        # Go's HTTP client sends the body's own length, never a Content-Length header it is given.
        if h['name'].lower() == 'content-length':
            continue
        if h['name'] == AGENT_TOKEN_HEADER:
            # Shares the --agent-id flag with an {agentId} path parameter when there is one.
            params.append({'name': h['name'], 'in': 'InAgentToken', 'flag': flags.setdefault('agentId', 'agent-id'),
                           'usage': h.get('description', ''), 'required': True})
            continue
        params.append({'name': h['name'], 'in': 'InHeader', 'flag': flag_for(h['name'], camel_to_kebab(h['name'])),
                       'usage': h.get('description', ''), 'orgUUID': org_uuid(h)})

    upload = UPLOADS.get((collection_name, method, path))
    if upload:
        UPLOADS_USED.add((collection_name, method, path))
        taken = {p['flag'] for p in params if p.get('flag')} | {'body', 'body-file'}
        for part in upload:
            if part.get('flag') in taken:
                raise SystemExit(f"{method} {path}: the form part {part['name']} has the flag "
                                 f"--{part['flag']}, which another flag already uses")
        upload = [dict(part, example=part_example(ep, part)) for part in upload]
    elif ep.get('form'):
        UNDESCRIBED_FORMS.append((collection_name, method, path))

    body = None
    if ep.get('has_body', False) and not upload:
        fields = []
        if not complex_body:
            for f in body_fields:
                key = kebab_to_go_var(camel_to_kebab(f['name']))
                if key in flags:
                    # A field that repeats a parameter's name sends that parameter's
                    # value, when both are strings.
                    if f['type'] == 'string':
                        fields.append({'name': f['name'], 'flag': flags[key], 'type': 'string'})
                    continue
                flags[key] = camel_to_kebab(f['name'])
                fields.append({'name': f['name'], 'flag': flags[key], 'type': f['type']})
        body = fields

    time_range = None
    # --last sets both ends of a range, so it needs both parameters.
    if {'from', 'to'} <= {p['name'] for p in query_params}:
        time_range = 'TimeEpochMs' if path in EPOCH_MS_PATHS else 'TimeISO'

    facts = ep.get('facts', {})
    # A tested fact wins over the type the spec documents.
    content_type = facts.get('x-webex-content-type') or ep.get('content_type') or ''
    org_in_answer = facts.get('x-webex-org-in-answer')
    where = f'{method} {path}'
    spec_file = SPEC_FILES.get(collection_name, '')
    body_facts = body_facts_of(ep, facts) if body is not None else None
    return {
        'command': ep['command'], 'aliases': ep.get('aliases') or [],
        'summary': ep.get('original_name', ep['command']), 'description': ep.get('description', ''),
        'notes': facts.get('x-webex-notes', ''),
        'method': method, 'host': host, 'path': path, 'params': params, 'body': body, 'upload': upload,
        'bodyExample': ep.get('body_example', '') if body is not None else '',
        'paging': paging_literal(ep, host, paging_overrides), 'timeRange': time_range,
        'accept': facts.get('x-webex-accept') or ep.get('accept') or '',
        'contentType': '' if content_type == 'application/json' else content_type,
        'orgInBody': bool(facts.get('x-webex-org-in-body')),
        'otherOrgs': org_in_answer == 'other-orgs',
        'orgFields': org_in_answer if isinstance(org_in_answer, list) else [],
        'put': put_mode(ep, facts),
        'bodyFacts': with_refs(body_facts, spec_file, where),
        'answerFacts': with_refs({'fields': ep['answer_facts']}, spec_file, where) if ep.get('answer_facts') else None,
        'listItems': list_items_of(ep, facts, spec_file),
        'job': job_of(ep, facts, spec_file),
        'needsFirst': needs_first_of(ep, facts, spec_file),
        'refused': refused_of(ep, facts),
        'redact': redacts_secrets(collection_name, ep['path']),
        'private': is_private_api(collection_name, ep['path']),
    }


# Each exported operation's Go name, by its spec file and route_key, for the
# facts that name another operation.
EXPORTED = {}

OP_REF = re.compile(r'@@op:([^@|]+)\|([^@]*)@@')


def op_ref(spec_file, route, where, method=None):
    """A placeholder for the Go name of the operation a fact names, which
    resolve_op_refs replaces once every area is generated. route is
    "METHOD /path" in the fact's own spec, or "<spec file> METHOD /path";
    method, when given, is the only method it may have."""
    parts = route.split() if isinstance(route, str) else []
    if len(parts) == 3:
        spec_file, parts = parts[0], parts[1:]
    if len(parts) != 2 or parts[0] not in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE') or not parts[1].startswith('/'):
        raise SystemExit(f'{where}: {route!r} must be "METHOD /path", or a spec file and that')
    if method and parts[0] != method:
        raise SystemExit(f'{where}: {route!r} must be a {method}, since the fact says it reads')
    return f'@@op:{spec_file} {route_key(*parts)}|{where}@@'


def resolve_op_refs(source):
    """source with each op_ref placeholder replaced by the operation's Go name."""
    def name(m):
        spec_file, key = m.group(1).split(' ', 1)
        found = EXPORTED.get((spec_file, key))
        if found is None:
            raise SystemExit(f'{m.group(2)}: a fact names {key} in {spec_file}, which is not an exported operation')
        return found
    return OP_REF.sub(name, source)


def plain(value):
    """A fact's value without the evidence overlays.merge records inside it."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items() if k != overlays.EVIDENCE_OF}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def fact_evidence(ep, key):
    return ep.get('facts_evidence', {}).get(key, '')


def with_refs(facts, spec_file, where):
    """Body or answer facts with each field's x-webex-ref as placeholders for the
    operations it names: {'list': op} or {'by': field, 'lists': {value: op}}."""
    if not facts:
        return facts
    fields = []
    for f in facts.get('fields', []):
        ref = plain(f.get('ref'))
        at = f"{where} {f['path']}"
        if isinstance(ref, str):
            f = dict(f, ref={'list': op_ref(spec_file, ref, at, 'GET')})
        elif isinstance(ref, dict) and set(ref) == {'by', 'lists'} and ref['lists']:
            f = dict(f, ref={'by': ref['by'], 'lists': {v: op_ref(spec_file, r, at, 'GET') for v, r in ref['lists'].items()}})
        elif ref is not None:
            raise SystemExit(f'{at}: x-webex-ref must be a route, or {{"by": field, "lists": {{value: route}}}}')
        fields.append(f)
    return dict(facts, fields=fields)


def list_items_of(ep, facts, spec_file):
    value = plain(facts.get('x-webex-list-items'))
    if value is None:
        return None
    where = f"{ep['method']} {ep['path']}"
    if ep['method'] != 'GET' or not isinstance(value, dict) or set(value) != {'partial'}:
        raise SystemExit(f'{where}: x-webex-list-items goes on a GET and must be {{"partial": route}}')
    return {'partial': op_ref(spec_file, value['partial'], where, 'GET'),
            'evidence': fact_evidence(ep, 'x-webex-list-items')}


JOB_KEYS = {'status', 'errors', 'id', 'state', 'done', 'failed'}


def job_of(ep, facts, spec_file):
    value = plain(facts.get('x-webex-job'))
    if value is None:
        return None
    where = f"{ep['method']} {ep['path']}"
    states = lambda v: isinstance(v, list) and v and all(isinstance(s, str) and s for s in v)
    if ep['method'] != 'POST' or not isinstance(value, dict) or set(value) - JOB_KEYS or \
            not all(isinstance(value.get(k), str) and value[k] for k in ('status', 'id', 'state')) or \
            not states(value.get('done')) or ('failed' in value and not states(value['failed'])):
        raise SystemExit(f'{where}: x-webex-job goes on a POST and needs status, id and state, and done as a list '
                         f'of states; it takes only {", ".join(sorted(JOB_KEYS))}')
    job = dict(value, status=op_ref(spec_file, value['status'], where, 'GET'), evidence=fact_evidence(ep, 'x-webex-job'))
    if value.get('errors'):
        job['errors'] = op_ref(spec_file, value['errors'], where, 'GET')
    return job


SAME_SIDE = re.compile(r'(path|query|body):\S+')


def needs_first_of(ep, facts, spec_file):
    value = plain(facts.get('x-webex-needs-first'))
    if value is None:
        return None
    where = f"{ep['method']} {ep['path']}"
    same = value.get('same') if isinstance(value, dict) else None
    if not {'op', 'same'} <= set(value or {}) <= {'op', 'same', 'when'} or not isinstance(same, dict) or not same or \
            not all(SAME_SIDE.fullmatch(s) for pair in same.items() for s in pair) or \
            not isinstance(value.get('when', ''), str):
        raise SystemExit(f'{where}: x-webex-needs-first must be {{"op": route, "same": {{side: side}}, "when": text}}, '
                         'each side path:<name>, query:<name> or body:<path>, and when optional')
    return {'op': op_ref(spec_file, value['op'], where), 'same': same, 'when': value.get('when', ''),
            'evidence': fact_evidence(ep, 'x-webex-needs-first')}


def refused_of(ep, facts):
    value = plain(facts.get('x-webex-refused'))
    if value is None:
        return None
    if ep['method'] == 'GET' or not isinstance(value, dict) or set(value) != {'list', 'name', 'message'} or \
            not all(isinstance(v, str) and v for v in value.values()):
        raise SystemExit(f"{ep['method']} {ep['path']}: x-webex-refused goes on a write and must be "
                         '{"list": path, "name": path, "message": path}')
    return dict(value, evidence=fact_evidence(ep, 'x-webex-refused'))


# Go constants for the values of x-webex-put, x-webex-clear, x-webex-computed and
# x-webex-omitted.
PUT_MODES = {'keep-omitted': 'PutKeepOmitted'}
CLEARS = {'either': 'ClearEither', 'never': 'ClearNever', 'null': 'ClearNull'}
COMPUTED = {'always': 'ComputedAlways', 'default': 'ComputedDefault'}
OMITTED = {'clears': 'OmittedClears', 'keeps': 'OmittedKeeps'}


def put_mode(ep, facts):
    """The Go constant for an endpoint's x-webex-put, or ''."""
    mode = facts.get('x-webex-put')
    if mode is None:
        return ''
    if mode not in PUT_MODES:
        raise SystemExit(f"{ep['method']} {ep['path']}: x-webex-put {mode!r} is not one of {', '.join(PUT_MODES)}")
    return PUT_MODES[mode]


def body_facts_of(ep, facts):
    """An endpoint's body facts, with x-webex-required-when, or None when there
    are none."""
    found = ep.get('body_facts', {})
    when = [rule for name, rule in sorted(facts.get('x-webex-required-when', {}).items()) if name != overlays.EVIDENCE_OF]
    for field in found.get('fields', []):
        for key, out, values in (('x-webex-clear', 'clear', CLEARS), ('x-webex-computed', 'computed', COMPUTED),
                                 ('x-webex-omitted', 'omitted', OMITTED)):
            if out in field and field[out] not in values:
                raise SystemExit(f"{ep['method']} {ep['path']}: {key} {field[out]!r} on {field['path']} "
                                 f"is not one of {', '.join(values)}")
        if field.get('computed') and field['path'] in found.get('required', []):
            # Webex sets a computed field, so a write never needs it.
            raise SystemExit(f"{ep['method']} {ep['path']}: {field['path']} is x-webex-computed and required; "
                             "take it out of the schema's required list")
    if not (found.get('required') or found.get('fields') or when):
        return None
    facts = {'required': found.get('required', []), 'requiredEvidence': found.get('requiredEvidence', {}),
             'fields': found.get('fields', []),
             'requiredWhen': [dict(w, evidence=w.get(overlays.EVIDENCE_OF, {}).get('field', '')) for w in when]}
    if BULK_PATH.search(ep['path']):
        # No probe has sent a bulk request, whose items can also be deletes that
        # carry only an ID, so its facts stay those of the spec.
        facts['requiredEvidence'] = {}
        facts['fields'] = [{k: v for k, v in f.items() if k != 'evidence'} for f in facts['fields']]
        facts['requiredWhen'] = [dict(w, evidence='') for w in facts['requiredWhen']]
    return facts


BULK_PATH = re.compile(r'/bulk$')


def go_strings(values):
    return '[]string{' + ', '.join(go_string(v) for v in values) + '}'


def go_string_map(values):
    return 'map[string]string{' + ', '.join(f'{go_string(k)}: {go_string(v)}' for k, v in sorted(values.items())) + '}'


# The Go names of the facts a field's evidence is keyed by; a clear is keyed by
# the clear it confirmed.
FIELD_FACT_RULES = {'readOnly': 'RuleReadOnly', 'notNull': 'RuleNotNull',
                    'writeEnum': 'RuleWriteEnum', 'pattern': 'RulePattern', 'immutable': 'RuleImmutable',
                    'writeOnly': 'RuleWriteOnly', 'computed': 'RuleComputed', 'ref': 'RuleRef',
                    'readAs': 'RuleReadAs', 'omitted': 'RuleOmitted', 'whole': 'RuleWhole'}
CLEAR_RULES = {'never': 'RuleClearNever', 'either': 'RuleClearEither', 'null': 'RuleClearNull'}


def ref_literal(ref):
    if 'list' in ref:
        return f"&Ref{{List: {ref['list']}}}"
    lists = ', '.join(f'{go_string(v)}: {op}' for v, op in sorted(ref['lists'].items()))
    return f"&Ref{{By: {go_string(ref['by'])}, Lists: map[string]*Operation{{{lists}}}}}"


def field_facts_literal(f):
    """One FieldFacts literal."""
    parts = [f'Path: {go_string(f["path"])}']
    if f.get('readOnly'):
        parts.append('ReadOnly: true')
    if f.get('writeOnly'):
        parts.append('WriteOnly: true')
    if f.get('computed'):
        parts.append(f'Computed: {COMPUTED[f["computed"]]}')
    if f.get('readAs'):
        parts.append(f'ReadAs: {go_string(f["readAs"])}')
    if f.get('notNull'):
        parts.append('NotNull: true')
    if f.get('clear'):
        parts.append(f'Clear: {CLEARS[f["clear"]]}')
    if f.get('writeEnum'):
        parts.append(f'WriteEnum: {go_strings(f["writeEnum"])}')
    if f.get('pattern'):
        parts.append(f'Pattern: {go_string(f["pattern"])}')
    if f.get('immutable'):
        parts.append('Immutable: true')
    if f.get('omitted'):
        parts.append(f'Omitted: {OMITTED[f["omitted"]]}')
    if f.get('whole'):
        parts.append('Whole: true')
    if f.get('evidence'):
        rules = dict(FIELD_FACT_RULES, clear=CLEAR_RULES.get(f.get('clear'), ''))
        parts.append('Evidence: map[Rule]string{' + ', '.join(
            f'{rules[k]}: {go_string(v)}' for k, v in sorted(f['evidence'].items())) + '}')
    return '{' + ', '.join(parts) + '}'


def body_facts_literal(facts):
    """The &BodyFacts{...} lines of an operation literal."""
    lines = ['\tBodyFacts: &BodyFacts{']
    if facts['required']:
        lines.append(f'\t\tRequired: {go_strings(facts["required"])},')
    if facts['requiredEvidence']:
        lines.append(f'\t\tRequiredEvidence: {go_string_map(facts["requiredEvidence"])},')
    if facts['requiredWhen']:
        lines.append('\t\tRequiredWhen: []RequiredWhen{')
        for w in facts['requiredWhen']:
            evidence = f', Evidence: {go_string(w["evidence"])}' if w.get('evidence') else ''
            lines.append(f'\t\t\t{{Field: {go_string(w["field"])}, In: {go_strings(w["in"])}, '
                         f'Required: {go_strings(w["required"])}{evidence}}},')
        lines.append('\t\t},')
    if facts['fields']:
        lines.append('\t\tFields: []FieldFacts{')
        lines.extend(f'\t\t\t{field_facts_literal(f)},' for f in facts['fields'])
        lines.append('\t\t},')
    return lines + ['\t},']


def operation_facts_literal(op):
    """The lines of an operation literal for its answer facts and refusals; the
    facts that name operations are operation_pointer_facts."""
    lines = []
    if op['answerFacts']:
        lines.append('\tAnswerFacts: &AnswerFacts{Fields: []FieldFacts{')
        lines.extend(f'\t\t{field_facts_literal(f)},' for f in op['answerFacts']['fields'])
        lines.append('\t}},')
    if op['refused']:
        r = op['refused']
        evidence = f', Evidence: {go_string(r["evidence"])}' if r['evidence'] else ''
        lines.append(f"\tRefused: &Refused{{List: {go_string(r['list'])}, Name: {go_string(r['name'])}, "
                     f"Message: {go_string(r['message'])}{evidence}}},")
    return lines


def operation_pointer_facts(name, op):
    """The statements that set the facts of the operation called name that name
    other operations."""
    lines = []
    for facts, kind in ((op['bodyFacts'], 'BodyFacts'), (op['answerFacts'], 'AnswerFacts')):
        for i, f in enumerate(facts['fields'] if facts else []):
            if f.get('ref'):
                lines.append(f'\t{name}.{kind}.Fields[{i}].Ref = {ref_literal(f["ref"])}')
    evidence = lambda fact: f', Evidence: {go_string(fact["evidence"])}' if fact['evidence'] else ''
    if op['listItems']:
        lines.append(f"\t{name}.ListItems = &ListItems{{Partial: {op['listItems']['partial']}{evidence(op['listItems'])}}}")
    if op['job']:
        job = op['job']
        fields = [f"Status: {job['status']}"]
        if job.get('errors'):
            fields.append(f"Errors: {job['errors']}")
        fields += [f"ID: {go_string(job['id'])}", f"State: {go_string(job['state'])}", f"Done: {go_strings(job['done'])}"]
        if job.get('failed'):
            fields.append(f"Failed: {go_strings(job['failed'])}")
        lines.append(f'\t{name}.Job = &Job{{' + ', '.join(fields) + evidence(job) + '}')
    if op['needsFirst']:
        n = op['needsFirst']
        when = f", When: {go_string(n['when'])}" if n['when'] else ''
        lines.append(f"\t{name}.NeedsFirst = &NeedsFirst{{Op: {n['op']}, Same: {go_string_map(n['same'])}{when}{evidence(n)}}}")
    return lines


# The routes of the facts webexapi.Client.Send acts on, gathered from every
# operation: webexapi gets them as served paths, since it sends requests that no
# operation describes too.
ORG_IN_BODY_ROUTES = set()
OTHER_ORG_ROUTES = set()
ORG_FIELD_ROUTES = {}
REFUSED_ROUTES = {}


def served_route(method, path):
    """A route as webexapi matches it: the method and the path's segments without
    a leading v1, each path parameter written *."""
    segments = path.strip('/').split('/')
    if segments and segments[0] == 'v1':
        segments = segments[1:]
    out = []
    for s in segments:
        if re.fullmatch(r'\{[^}]+\}', s):
            out.append('*')
        elif '{' in s:
            raise SystemExit(f'{method} {path}: a fact on a route whose segment {s} is part parameter '
                             'cannot be matched by webexapi')
        else:
            out.append(s)
    return method, tuple(out)


def record_route_facts(op):
    if op['refused']:
        r = op['refused']
        found = (r['list'], r['name'], r['message'])
        if REFUSED_ROUTES.setdefault(served_route(op['method'], op['path']), found) != found:
            raise SystemExit(f"{op['method']} {op['path']}: two specs give its refusals differently")
    if not (op['orgInBody'] or op['otherOrgs'] or op['orgFields']):
        return
    route = served_route(op['method'], op['path'])
    if op['orgInBody']:
        ORG_IN_BODY_ROUTES.add(route)
    if op['otherOrgs']:
        OTHER_ORG_ROUTES.add(route)
    if op['orgFields']:
        if ORG_FIELD_ROUTES.setdefault(route, op['orgFields']) != op['orgFields']:
            raise SystemExit(f"{op['method']} {op['path']}: two specs give its answer different org fields")


def generate_facts_file(errors):
    """Go source for sdk/webexapi's tables of the facts Send acts on. errors are
    the known error answers, by name."""
    def routes(name, comment, entries):
        lines = [comment, f'var {name} = []route{{']
        for method, segments in sorted(entries):
            lines.append(f'\t{{{go_string(method)}, []string{{' + ', '.join(go_string(s) for s in segments) + '}},')
        return lines + ['}', '']

    lines = ['// Code generated by codegen/generate_cli.py from codegen/overlays; DO NOT EDIT.', '',
             'package webexapi', '']
    lines += routes('orgInBodyRoutes', '// orgInBodyRoutes take the organization a write is for only in the body.',
                    ORG_IN_BODY_ROUTES)
    lines += routes('otherOrgRoutes', '// otherOrgRoutes are reads whose answers rightly name other organizations.',
                    OTHER_ORG_ROUTES)
    lines += ['// orgFieldRoutes are reads whose answers name their organization in these fields.',
              'var orgFieldRoutes = []orgFieldRoute{']
    for (method, segments), fields in sorted(ORG_FIELD_ROUTES.items()):
        lines.append(f'\t{{route{{{go_string(method)}, []string{{' + ', '.join(go_string(s) for s in segments) + '}}, '
                     '[]string{' + ', '.join(go_string(f) for f in fields) + '}},')
    lines += ['}', '', '// refusedRoutes are writes whose successful answers list the items Webex refused.',
              'var refusedRoutes = []refusedRoute{']
    for (method, segments), (items, name, message) in sorted(REFUSED_ROUTES.items()):
        lines.append(f'\t{{route{{{go_string(method)}, []string{{' + ', '.join(go_string(s) for s in segments) + '}}, '
                     f'{go_string(items)}, {go_string(name)}, {go_string(message)}}},')
    lines += ['}', '', '// knownErrors are the answers Webex is known to give for an object that is gone, and for',
              '// a route that does not exist.', 'var knownErrors = []knownError{']
    for name, e in sorted(errors.items(), key=lambda kv: (kv[1]['status'], kv[0])):
        fields = [f"Status: {e['status']}"]
        if e.get('contains'):
            fields.append(f"Contains: {go_string(e['contains'].lower())}")
        if e.get('startsWith'):
            fields.append(f"StartsWith: {go_string(e['startsWith'].lower())}")
        if e['means'] == 'no-route':
            fields.append('NoRoute: true')
        elif e['means'] != 'gone':
            raise SystemExit(f"x-webex-errors {name}: means must be gone or no-route")
        lines.append(f'\t{{{", ".join(fields)}}}, // {name}')
    lines.append('}')
    return '\n'.join(lines) + '\n'


def document_errors():
    """The known error answers of every overlay, by name."""
    errors = {}
    for spec_file in SPEC_FILES.values():
        for name, e in overlays.document_facts(spec_file).get('x-webex-errors', {}).items():
            if errors.setdefault(name, e) != e:
                raise SystemExit(f'x-webex-errors {name} differs between overlays; give each its own name')
    return errors


def route_word(segment):
    """A path segment as part of a Go name: {callParkId} is ByCallParkId."""
    if segment.startswith('{'):
        return 'By' + go_identifier(segment.strip('{}'))
    return go_identifier(segment)


def route_name(area, method, path):
    """The Go name of an operation: its area, method and path, such as
    CcGetOrganizationByOrgidV2Team."""
    return go_identifier(area) + method.capitalize() + ''.join(route_word(s) for s in path.strip('/').split('/'))


def request_shape(ep):
    """What a listing says a request carries: its parameter and body field names."""
    return (tuple(sorted(p['name'] for p in ep.get('path_params', []))),
            tuple(sorted(p['name'] for p in ep.get('query_params', []))),
            tuple(sorted(h['name'] for h in ep.get('extra_headers', []))),
            tuple(sorted((f['name'], f['type']) for f in ep.get('body_fields', []))),
            bool(ep.get('has_body')), bool(ep.get('complex_body')))


def operation_ids(area, endpoints, names=None):
    """The Go names of an area's listings, in order, and the routes to export as
    one operation combining their listings: exported name → listing indexes.

    A name is made from the operation's route alone, so it means the same request
    whatever the CLI commands are called and in whatever order the collection lists
    them. A route the collection lists more than once is exported once, on its first
    listing, when every listing sends the same request; otherwise it is exported as
    an operation combining them, which is not a CLI command. The other listings are
    unexported, for the CLI's commands.

    names maps each name ever exported to its route ("GET /path"). A name given to
    one route is never exported for another, since programs built against it would
    call the new route. Routes spelled alike that no name was given to are not
    exported, since neither name would say which route it is."""
    names = names if names is not None else {}
    routes = {}
    for i, ep in enumerate(endpoints):
        routes.setdefault((ep['method'], ep['path']), []).append(i)
    spellings = {}
    for method, path in routes:
        spellings.setdefault(route_name(area, method, path), []).append((method, path))
    ids = [None] * len(endpoints)
    combined = {}
    for (method, path), listings in routes.items():
        name = route_name(area, method, path)
        unexported = f'{name[0].lower()}{name[1:]}'
        owner = names.get(name)
        blocked = None
        if owner is None and len(spellings[name]) > 1:
            blocked = f"{' and '.join(f'{m} {p}' for m, p in spellings[name])} are all spelled {name}; none is exported"
        elif owner is not None and owner != f'{method} {path}':
            blocked = f'{method} {path} is spelled {name}, which {owner} was given; it is not exported'
        if blocked:
            print(f'  WARNING: {blocked}')
            route = spellings[name].index((method, path)) + 1
            for n, i in enumerate(listings, 1):
                ids[i] = f'{unexported}_route{route}_{n}'
            continue
        one_request = len({request_shape(endpoints[i]) for i in listings}) == 1
        for n, i in enumerate(listings, 1):
            ids[i] = name if one_request and n == 1 else f'{unexported}_{n}'
        if not one_request:
            combined[name] = listings
    return ids, combined


def combine_operations(ops):
    """One operation with every listing's parameters and body fields, or None
    when two listings put a parameter in different places or give a body field
    different types."""
    first = ops[0]
    params, places = [], {}
    for op in ops:
        for p in op['params']:
            if p['name'] in places:
                if places[p['name']] != p['in']:
                    return None
                continue
            places[p['name']] = p['in']
            params.append(dict(p, required=p.get('required', False) and all(
                any(q['name'] == p['name'] and q.get('required') for q in other['params']) for other in ops)))
    body, types = None, {}
    for op in ops:
        if op['body'] is None:
            continue
        body = body if body is not None else []
        for f in op['body']:
            if types.setdefault(f['name'], f['type']) != f['type']:
                return None
            if not any(b['name'] == f['name'] for b in body):
                body.append(f)
    pagings = {op['paging'] for op in ops if op['paging']}
    ranges = {op['timeRange'] for op in ops if op['timeRange']}
    if len(pagings) > 1 or len(ranges) > 1:
        return None
    examples = {op['bodyExample'] for op in ops if op['bodyExample']}
    return dict(first, command='', aliases=[], params=params, body=body,
                bodyExample=examples.pop() if len(examples) == 1 else '',
                paging=next(iter(pagings), None), timeRange=next(iter(ranges), None),
                redact=any(op['redact'] for op in ops), private=any(op['private'] for op in ops))


def operation_literal(op_id, area, group, op):
    """Go source declaring one operation."""
    lines = [f'// {op_id} is {go_string(op["summary"])}: {op["method"]} {op["path"]}.',
             f'var {op_id} = &Operation{{',
             f'\tID: {go_string(op_id)}, Area: {go_string(area)}, Group: {go_string(group)}, Command: {go_string(op["command"])},']
    if op['aliases']:
        lines.append('\tAliases: []string{' + ', '.join(go_string(a) for a in op['aliases']) + '},')
    lines.append(f'\tSummary: {go_string(op["summary"])},')
    if op['description']:
        lines.append(f'\tDescription: {go_string(op["description"])},')
    if op['notes']:
        lines.append(f'\tNotes: {go_string(op["notes"])},')
    lines.append(f'\tMethod: {go_string(op["method"])}, Host: {HOSTS_GO[op["host"]]}, Path: {go_string(op["path"])},')
    if op['params']:
        lines.append('\tParams: []Param{')
        for p in op['params']:
            fields = [f'Name: {go_string(p["name"])}', f'In: {p["in"]}']
            if p.get('value'):
                fields.append(f'Value: {go_string(p["value"])}')
            else:
                fields.append(f'Flag: {go_string(p["flag"])}')
            if p.get('required'):
                fields.append('Required: true')
            if p.get('orgUUID'):
                fields.append('OrgUUID: true')
            if p.get('slashes'):
                fields.append('Slashes: true')
            if p.get('usage'):
                fields.append(f'Usage: {go_string(p["usage"])}')
            lines.append('\t\t{' + ', '.join(fields) + '},')
        lines.append('\t},')
    if op['body'] is not None:
        if op['body']:
            lines.append('\tBody: &Body{Fields: []BodyField{')
            for f in op['body']:
                lines.append(f'\t\t{{Name: {go_string(f["name"])}, Flag: {go_string(f["flag"])}, Type: {go_string(f["type"])}}},')
            lines.append('\t}},')
        elif op['bodyExample']:
            lines.append(f'\tBody: &Body{{Example: {go_string(op["bodyExample"])}}},')
        else:
            lines.append('\tBody: &Body{},')
    if op.get('upload'):
        lines.append('\tUpload: &Upload{Parts: []Part{')
        for part in op['upload']:
            fields = [f'Name: {go_string(part["name"])}', f'Kind: {part["kind"]}']
            if part.get('flag'):
                fields.append(f'Flag: {go_string(part["flag"])}')
            if part.get('required'):
                fields.append('Required: true')
            fields.append(f'Usage: {go_string(part["usage"])}')
            if part.get('example'):
                fields.append(f'Example: {go_string(part["example"])}')
            lines.append('\t\t{' + ', '.join(fields) + '},')
        lines.append('\t}},')
    if op['paging']:
        lines.append(f'\tPaging: {op["paging"]},')
    if op['timeRange']:
        lines.append(f'\tTimeRange: {op["timeRange"]},')
    if op['accept']:
        lines.append(f'\tAccept: {go_string(op["accept"])},')
    if op['contentType']:
        lines.append(f'\tContentType: {go_string(op["contentType"])},')
    if op['orgInBody']:
        lines.append('\tOrgInBody: true,')
    if op['otherOrgs']:
        lines.append('\tOtherOrgs: true,')
    if op['orgFields']:
        lines.append('\tOrgFields: []string{' + ', '.join(go_string(f) for f in op['orgFields']) + '},')
    if op['put']:
        lines.append(f'\tPut: {op["put"]},')
    if op['bodyFacts']:
        lines.extend(body_facts_literal(op['bodyFacts']))
    lines.extend(operation_facts_literal(op))
    if op['redact']:
        lines.append('\tRedact: true,')
    if op['private']:
        lines.append('\tPrivate: true,')
    lines.append('}')
    return lines


def generate_area_file(area, collection_name, host, is_calling, groups, paging_overrides=None, names=None):
    """Go source for one area's groups and operations, and its counts. names is
    operation_ids' record of exported names, and gains this area's."""
    names = names if names is not None else {}
    group_lines, kept = [], []
    skip_groups = SKIP_GROUPS.get(collection_name, set())
    for group_data in groups:
        group = group_data['group']
        endpoints = group_data['endpoints']
        if not endpoints:
            continue
        if group in skip_groups:
            print(f"  Skipping group '{group}' (hand-written override)")
            continue
        aliases = GROUP_ALIASES.get(collection_name, {}).get(group, [])
        summary = GROUP_DESCRIPTIONS.get(collection_name, {}).get(group, f'{kebab_to_pascal(group)} commands')
        fields = [f'Area: {go_string(area)}', f'Name: {go_string(group)}']
        if aliases:
            fields.append('Aliases: []string{' + ', '.join(go_string(a) for a in aliases) + '}')
        fields.append(f'Summary: {go_string(summary)}')
        group_lines.append('\t{' + ', '.join(fields) + '},')

        skip_cmds = SKIP_COMMANDS.get(collection_name, {}).get(group, set())
        for ep in endpoints:
            if ep['command'] in skip_cmds:
                print(f"    Skipping command '{ep['command']}' (custom override)")
            else:
                kept.append((group, ep))

    op_ids, combined = operation_ids(area, [ep for _, ep in kept], names)
    decls, ops, pointers = [], [], []
    for (group, ep), op_id in zip(kept, op_ids):
        host_of = resolve_base_url(collection_name, ep['path'], host)
        op = operation(ep, collection_name, host_of, is_calling, paging_overrides)
        record_route_facts(op)
        ops.append(op)
        if op_id[0].isupper():
            names[op_id] = f"{op['method']} {op['path']}"
            EXPORTED[(SPEC_FILES.get(collection_name, ''), route_key(op['method'], op['path']))] = op_id
        decls.append('')
        decls.extend(operation_literal(op_id, area, group, op))
        pointers.extend(operation_pointer_facts(op_id, op))
    for name, listings in combined.items():
        op = combine_operations([ops[i] for i in listings])
        if op is None:
            print(f"  WARNING: the listings of {ops[listings[0]]['method']} {ops[listings[0]]['path']} "
                  "disagree on a parameter's place or a field's type; it is not exported")
            continue
        names[name] = f"{op['method']} {op['path']}"
        EXPORTED[(SPEC_FILES.get(collection_name, ''), route_key(op['method'], op['path']))] = name
        literal = operation_literal(name, area, kept[listings[0]][0], op)
        literal.insert(1, '// It has the parameters of every listing of the route, and is not a CLI command.')
        decls.append('')
        decls.extend(literal)
        pointers.extend(operation_pointer_facts(name, op))
    if pointers:
        decls += ['', "// Go refuses an operation's initializer that names the operation itself, or one",
                  '// that names it, so the facts that name operations are set once they all exist.',
                  'func init() {', *pointers, '}']

    lines = ['// Code generated by codegen/generate_cli.py; DO NOT EDIT.', '',
             'package webexops', '', 'import "github.com/Cloverhound/webex-cli/sdk/webexapi"', '',
             'var _ = webexapi.Single', '',
             f'// {area}Groups are the {collection_name} command groups.',
             f'var {area}Groups = []Group{{', *group_lines, '}', '',
             f'// {area}Operations are the {collection_name} operations, in collection order.',
             f'var {area}Operations = []*Operation{{', *[f'\t{i},' for i in op_ids], '}']
    lines.extend(decls)
    return '\n'.join(lines) + '\n', len(group_lines), len(op_ids)


def generate_areas_file(areas, sources=()):
    """Go source listing every area's groups and operations, and every exported
    operation of the generated sources."""
    lines = ['// Code generated by codegen/generate_cli.py; DO NOT EDIT.', '', 'package webexops', '',
             'var areas = map[string]area{']
    for area in areas:
        lines.append(f'\t{go_string(area)}: {{{area}Groups, {area}Operations}},')
    lines += ['}', '', '// exported are the exported operations, by name.', 'var exported = []*Operation{']
    lines.extend(f'\t{name},' for name in sorted(name for source in sources for name in EXPORTED_OPERATION.findall(source)))
    lines.append('}')
    return '\n'.join(lines) + '\n'


EXPORTED_OPERATION = re.compile(r'^var ([A-Z]\w*) = &Operation\{', re.MULTILINE)


def generate_forwards_file(sources):
    """Go source for the deprecated pkg/webexops: each exported operation of the
    generated sources, as the same *Operation sdk/webexops holds."""
    ops = sorted(name for source in sources for name in EXPORTED_OPERATION.findall(source))
    lines = ['// Code generated by codegen/generate_cli.py; DO NOT EDIT.', '', 'package webexops', '',
             'import "github.com/Cloverhound/webex-cli/sdk/webexops"', '', 'var (']
    lines.extend(f'\t{name} = webexops.{name}' for name in ops)
    lines.append(')')
    return '\n'.join(lines) + '\n'


def load_names(path):
    """The record of exported names. It cannot be rebuilt from the collections,
    so a missing file stops codegen rather than starting a new record."""
    if not os.path.exists(path):
        raise SystemExit(f"{path} is missing; restore it from git before running codegen.")
    with open(path) as f:
        return json.load(f)


def main():
    with open(SPEC_PATH) as f:
        spec = json.load(f)
    names = load_names(NAMES_PATH)

    for f in os.listdir(OPS_DIR):
        if f.startswith('zz_') and f.endswith('.go'):
            os.remove(os.path.join(OPS_DIR, f))

    areas, sources = [], []
    for collection_name, groups in spec.items():
        if collection_name not in COLLECTIONS:
            print(f"Skipping unknown collection: {collection_name}")
            continue
        area, host, is_calling = COLLECTIONS[collection_name]
        source, group_count, op_count = generate_area_file(area, collection_name, host, is_calling, groups,
                                                           names=names)
        areas.append(area)
        sources.append(source)
        print(f"{collection_name}: {group_count} groups, {op_count} operations → sdk/webexops/zz_{area}.go")
    # A fact can name an operation of an area generated after its own.
    sources = [resolve_op_refs(source) for source in sources]
    for area, source in zip(areas, sources):
        with open(os.path.join(OPS_DIR, f'zz_{area}.go'), 'w') as f:
            f.write(source)

    with open(os.path.join(OPS_DIR, 'zz_areas.go'), 'w') as f:
        f.write(generate_areas_file(sorted(areas), sources))
    with open(FORWARD_PATH, 'w') as f:
        f.write(generate_forwards_file(sources))
    with open(FACTS_PATH, 'w') as f:
        f.write(generate_facts_file(document_errors()))
    with open(NAMES_PATH, 'w') as f:
        json.dump(dict(sorted(names.items())), f, indent=1)
        f.write('\n')

    print("\nRunning gofmt...")
    result = subprocess.run(['gofmt', '-w', OPS_DIR, FORWARD_PATH, FACTS_PATH], capture_output=True, text=True)
    if result.returncode != 0:
        print(f"gofmt error: {result.stderr}")
    else:
        print("  gofmt sdk/webexops/ pkg/webexops/ sdk/webexapi/zz_facts.go OK")

    if UNPAGED_LISTS:
        print("\nWARNING: --paginate is off for these lists, whose item field neither the collection nor")
        print("codegen/paging_overrides.json gives. Measure them and add an override:")
        for route in sorted(set(UNPAGED_LISTS)):
            print(f"  {route}")
    redundant = paging.redundant_overrides(PAGED_ENDPOINTS)
    if redundant:
        print("\nWARNING: these codegen/paging_overrides.json entries match the derivation, or no")
        print("command uses them. Remove them:")
        for route in redundant:
            print(f"  {route}")
    unused = sorted(set(UPLOADS) - UPLOADS_USED)
    if unused:
        print("\nWARNING: no collection lists these UPLOADS routes in codegen/generate_cli.py. Remove them:")
        for collection_name, method, path in unused:
            print(f"  {collection_name}: {method} {path}")
    if UNDESCRIBED_FORMS:
        print("\nWARNING: OpenAPI gives the body of these routes only as a multipart form, so their")
        print("commands send none. Add each to UPLOADS in codegen/generate_cli.py, or to SKIP_COMMANDS:")
        for collection_name, method, path in sorted(set(UNDESCRIBED_FORMS)):
            print(f"  {collection_name}: {method} {path}")
    print("\nDone. Run 'go build ./...' to verify.")


if __name__ == "__main__":
    main()
