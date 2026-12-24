#!/usr/bin/env python3
"""Extract enriched API spec from Postman collections for Go CLI code generation.

Reuses normalization logic from extract_api_outline.py and adds:
- Full HTTP method & URL path
- Path params, query params with descriptions
- Request body field extraction with Go types
- Response codes, descriptions, OAuth scopes, extra headers
- CC version dedup (keep highest version per duplicate)
"""

from collections import Counter
import json
import glob
import os
import re
import openapi_spec
import overlays
from naming_overrides import (
    NAMING_OVERRIDES, GROUP_ALIASES, COLLECTION_MOVES, SUPERSEDED_ROUTES, RELEASED_ID_ALIASES,
    OPENAPI_ROUTE_GROUPS,
)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Import normalization from extract_api_outline
from extract_api_outline import (
    normalize_folder, resolve_folder, normalize_endpoint,
    dedup_commands, PHRASE_ABBREVIATIONS, VERB_MAP, FILLER,
)


# ── Body parsing ─────────────────────────────────────────────────────

POSTMAN_TYPE_MAP = {
    '<string>': 'string',
    '<number>': 'int64',
    '<integer>': 'int64',
    '<boolean>': 'bool',
    '<uuid>': 'string',
    '<float>': 'float64',
    '<double>': 'float64',
    '<long>': 'int64',
    '<date>': 'string',
    '<dateTime>': 'string',
}


def infer_go_type(value):
    """Map a Postman placeholder or literal to a Go type."""
    if isinstance(value, str):
        v = value.strip()
        if v in POSTMAN_TYPE_MAP:
            return POSTMAN_TYPE_MAP[v]
        # Enum-like: literal string value → string
        return 'string'
    if isinstance(value, bool):
        return 'bool'
    if isinstance(value, int):
        return 'int64'
    if isinstance(value, float):
        return 'float64'
    if isinstance(value, list):
        return '[]string'  # simplified
    if isinstance(value, dict):
        return 'object'
    if value is None:
        return 'string'
    return 'string'


def parse_body_fields(raw_body):
    """Parse Postman body JSON into typed field list.

    Returns (fields, complex_body) where:
    - fields: list of {name, type, description} for flat/shallow fields
    - complex_body: True if body has deep nesting requiring --body/--body-file only
    """
    if not raw_body or not raw_body.strip():
        return [], False

    try:
        body = json.loads(raw_body)
    except json.JSONDecodeError:
        return [], True  # unparseable → complex

    if not isinstance(body, dict):
        return [], True  # top-level array or primitive

    fields = []
    has_complex = False

    for key, value in body.items():
        # Postman writes key_0, key_1, ... for free-form (additionalProperties)
        # bodies; they are examples, not field names, so only --body can send them.
        if re.fullmatch(r'key_\d+', key):
            continue
        go_type = infer_go_type(value)

        if go_type == 'object':
            # Nested object → mark complex
            has_complex = True
            continue
        elif isinstance(value, list):
            if value and isinstance(value[0], dict):
                # Array of objects → complex
                has_complex = True
                continue
            else:
                go_type = '[]string'

        fields.append({
            'name': key,
            'type': go_type,
        })

    # If body has ONLY complex fields and no simple ones, mark whole body complex
    if not fields and has_complex:
        return [], True

    return fields, has_complex


def body_example(raw_body):
    """The collection's example body, indented, for help to show."""
    try:
        return json.dumps(json.loads(raw_body), indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        return raw_body.strip()


# ── URL path normalization ───────────────────────────────────────────

def normalize_url_path(path_segments, keep_trailing_slash=False):
    """Convert Postman path segments to a clean URL path.

    :var → {var} style path parameters.
    {{var}} → {var} (Postman env variables used as path params).
    {{var}}:action → {var}:action (preserves action suffixes like :export).
    Strips {{baseUrl}} prefix.
    """
    trailing = '/' if keep_trailing_slash and path_segments and path_segments[-1] == '' else ''
    parts = []
    for seg in path_segments:
        if not seg:
            continue
        if seg == '{{baseUrl}}':
            continue
        if seg.startswith('{{'):
            # {{var}} or {{var}}:action → {var} or {var}:action
            m = re.match(r'^\{\{(\w+)\}\}(.*)$', seg)
            if m:
                parts.append('{' + m.group(1) + '}' + m.group(2))
            continue
        if seg.startswith(':'):
            parts.append('{' + seg[1:] + '}')
        else:
            parts.append(seg)
    return '/' + '/'.join(parts) + trailing


def extract_path_version(path_segments):
    """Extract API version from URL path segments. Returns int (0 = unversioned)."""
    for seg in path_segments:
        m = re.match(r'^v(\d+)$', seg)
        if m:
            return int(m.group(1))
    return 0


# ── Scope extraction ─────────────────────────────────────────────────

def extract_scopes(description):
    """Extract OAuth scopes from description text."""
    if not description:
        return []
    return re.findall(r'spark(?:-admin)?:\w+', description)


# ── Example list responses ───────────────────────────────────────────

# When an example holds more than one array, the item array is the first of these.
ITEM_KEYS = ('items', 'Resources', 'data', 'objects', 'resources')
# Fields that state a list's size: the number of pages, or of items.
TOTAL_PAGES = ('meta.totalPages', 'pageInfo.totalPages', 'pagination.totalPages')
TOTAL_ITEMS = ('totalResults', 'totalResources', 'meta.total_count')


def example_list(responses):
    """The item array of the first successful example response, and the field
    that states the list's size, or None when that example is not a list.

    {'items': ''} is a bare array."""
    for resp in responses:
        if not 200 <= (resp.get('code') or 0) < 300:
            continue
        try:
            body = json.loads(resp.get('body') or '')
        except ValueError:
            return None
        if isinstance(body, list):
            return {'items': ''}
        if not isinstance(body, dict):
            return None
        arrays = [k for k, v in body.items() if isinstance(v, list) and k != 'schemas']
        items = next((k for k in ITEM_KEYS if k in arrays), arrays[0] if len(arrays) == 1 else None)
        if items is None:
            return None
        shape = {'items': items}
        for kind, paths in (('totalPages', TOTAL_PAGES), ('totalItems', TOTAL_ITEMS)):
            for path in paths:
                head, _, tail = path.partition('.')
                value = body.get(head)
                if tail:
                    value = value.get(tail) if isinstance(value, dict) else None
                # Postman examples often hold a type placeholder instead of a number.
                if isinstance(value, int) or value in ('<integer>', '<long>'):
                    shape[kind] = path
                    break
        return shape
    return None


# ── Endpoint extraction ──────────────────────────────────────────────

def extract_endpoint(item, keep_trailing_slash=False):
    """Extract full endpoint spec from a Postman item."""
    req = item.get('request', {})
    if not req:
        return None

    method = req.get('method', 'GET').upper()
    url = req.get('url', {})
    path_segments = url.get('path', [])
    url_path = normalize_url_path(path_segments, keep_trailing_slash)
    version = extract_path_version(path_segments)

    # Path params
    path_params = []
    for var in url.get('variable', []):
        path_params.append({
            'name': var.get('key', ''),
            'description': var.get('description', ''),
        })

    # Also extract {{var}} path params not listed in url.variable
    # (Postman sometimes uses env variable syntax for path params like {{flowId}})
    existing_param_names = {p['name'] for p in path_params}
    for seg in path_segments:
        if seg.startswith('{{') and seg != '{{baseUrl}}':
            m = re.match(r'^\{\{(\w+)\}\}', seg)
            if m and m.group(1) not in existing_param_names:
                path_params.append({'name': m.group(1), 'description': ''})
                existing_param_names.add(m.group(1))

    # Query params
    query_params = []
    for q in url.get('query', []):
        if q.get('disabled'):
            continue
        query_params.append({
            'name': q.get('key', ''),
            'description': q.get('description', ''),
        })

    # Body
    body_raw = req.get('body', {}).get('raw', '') if req.get('body') else ''
    body_fields, complex_body = parse_body_fields(body_raw)

    # Description
    description = req.get('description', '') or ''

    # Scopes
    scopes = extract_scopes(description)

    # Response code
    responses = item.get('response', [])
    response_code = responses[0].get('code') if responses else None

    # Extra headers (non-standard ones)
    extra_headers = []
    for h in req.get('header', []):
        key = h.get('key', '')
        if key not in ('Content-Type', 'Accept', 'Authorization'):
            extra_headers.append({
                'name': key,
                'description': h.get('description', ''),
            })

    endpoint = {
        'original_name': item['name'],
        'method': method,
        'path': url_path,
        'version': version,
        'path_params': path_params,
        'query_params': query_params,
        'body_fields': body_fields,
        'complex_body': complex_body,
        'has_body': bool(body_raw.strip()),
        'description': description,
        'scopes': scopes,
        'response_code': response_code,
        'example_list': example_list(responses) if method == 'GET' else None,
        'extra_headers': extra_headers,
    }
    # Flags give a flat body's fields; any other body is sent only with --body.
    if complex_body:
        endpoint['body_example'] = body_example(body_raw)
    return endpoint


# ── CC version dedup ─────────────────────────────────────────────────

def dedup_version_key(ep):
    """Create a key for version deduplication.

    Normalizes path by stripping /vN/ segment to group same endpoints.
    """
    path = ep['path']
    # Remove /v1/, /v2/, /v3/ etc.
    normalized = re.sub(r'/v\d+/', '/', path)
    return f"{ep['method']}:{normalized}"


def dedup_cc_versions(endpoints, folder_name):
    """Deduplicate versioned CC endpoints.

    Default: keep only highest version.
    Exception — Subscriptions: keep both v1 and v2.
    """
    is_subscriptions = 'subscription' in folder_name.lower()

    # Group by dedup key
    groups = {}
    for ep in endpoints:
        key = dedup_version_key(ep)
        if key not in groups:
            groups[key] = []
        groups[key].append(ep)

    result = []
    for key, eps in groups.items():
        if len(eps) == 1:
            result.append(eps[0])
            continue

        # Multiple versions of same endpoint
        eps.sort(key=lambda e: e['version'])

        if is_subscriptions:
            # Keep all versions, label with version suffix
            for ep in eps:
                v = ep['version']
                ep['_version_suffix'] = f'-v{v}'
                result.append(ep)
        else:
            # Keep only highest version
            result.append(eps[-1])

    return result


# ── Main extraction ──────────────────────────────────────────────────

def extract_collection(filepath, keep_trailing_slash=False):
    """Extract all groups and endpoints from a Postman collection."""
    with open(filepath) as f:
        data = json.load(f)

    collection_name = data['info']['name']
    is_cc = 'contact center' in collection_name.lower()

    folders = []
    for item in data.get('item', []):
        if 'item' not in item:
            continue

        raw_folder = item['name']
        norm_folder = resolve_folder(normalize_folder(raw_folder))

        endpoints = []
        for child in item['item']:
            if 'request' not in child:
                continue
            ep = extract_endpoint(child, keep_trailing_slash)
            if ep:
                endpoints.append(ep)

        # CC version dedup
        if is_cc:
            endpoints = dedup_cc_versions(endpoints, raw_folder)

        # Generate command names
        for ep in endpoints:
            cmd = normalize_endpoint(ep['original_name'], norm_folder)
            # Apply version suffix if present (Subscriptions v1/v2)
            if '_version_suffix' in ep:
                cmd += ep['_version_suffix']
                del ep['_version_suffix']
            ep['command'] = cmd

        folders.append({
            'original_folder': raw_folder,
            'group': norm_folder,
            'endpoints': endpoints,
        })

    return collection_name, folders


def example_shape(example):
    """A body example's fields and value types. Postman fills an example's enum
    values at random, so two listings of one request rarely agree on them."""
    def shape(value):
        if isinstance(value, dict):
            return {k: shape(v) for k, v in value.items()}
        if isinstance(value, list):
            return sorted({json.dumps(shape(v), sort_keys=True) for v in value})
        return type(value).__name__
    try:
        return shape(json.loads(example))
    except (TypeError, ValueError):
        return example


def request_key(ep):
    """Everything a listing says its request sends; listings with one key and
    compatible list examples are one command."""
    return json.dumps([
        ep['method'], ep['path'],
        sorted(p['name'] for p in ep['path_params']),
        sorted(p['name'] for p in ep['query_params']),
        sorted(h['name'] for h in ep['extra_headers']),
        sorted((f['name'], f['type']) for f in ep['body_fields']),
        ep['has_body'], ep['complex_body'], example_shape(ep.get('body_example')),
    ], sort_keys=True)


def same_list(a, b):
    """Whether two listings' list examples, which paging reads, agree; a listing
    without one agrees with any."""
    return a.get('example_list') is None or b.get('example_list') is None or a['example_list'] == b['example_list']


def fuller(a, b):
    return b if len(b.strip()) > len(a.strip()) else a


def absorb(kept, other):
    """Give the kept listing the other's documentation wherever it says more."""
    kept['description'] = fuller(kept['description'], other['description'])
    kept['scopes'] = list(dict.fromkeys(kept['scopes'] + other['scopes']))
    if kept.get('example_list') is None:
        kept['example_list'] = other.get('example_list')
    for kind in ('path_params', 'query_params', 'extra_headers', 'body_fields'):
        theirs = {p['name']: p for p in other[kind]}
        for p in kept[kind]:
            if 'description' in theirs[p['name']]:
                p['description'] = fuller(p.get('description', ''), theirs[p['name']]['description'])


def collapse_identical(group, endpoints):
    """One command for each request a group's listings send, under its first
    listing's name. Listings of one route that send different requests stay
    separate commands."""
    kept, routes = {}, {}
    result = []
    for ep in endpoints:
        listings = kept.setdefault(request_key(ep), [])
        same = next((k for k in listings if same_list(k, ep)), None)
        if same is not None:
            absorb(same, ep)
            continue
        listings.append(ep)
        routes.setdefault((ep['method'], ep['path']), []).append(ep)
        result.append(ep)
    for (method, path), listings in routes.items():
        if len(listings) > 1:
            print(f"  WARNING: {group}: {method} {path} is listed with different requests: "
                  f"{', '.join(e['original_name'] for e in listings)}; each stays a command")
    return result


def merge_folders(folders):
    """Merge folders that map to the same group name."""
    merged = {}
    order = []
    for f in folders:
        group = f['group']
        if group not in merged:
            merged[group] = {
                'original_folders': [],
                'group': group,
                'endpoints': [],
            }
            order.append(group)
        merged[group]['original_folders'].append(f['original_folder'])
        merged[group]['endpoints'].extend(f['endpoints'])

    for g in order:
        merged[g]['endpoints'] = collapse_identical(g, merged[g]['endpoints'])
        dedup_commands(merged[g]['endpoints'])

    return [merged[g] for g in order]


def apply_naming_overrides(collection_name, folders):
    """Resolve explicit naming exceptions and identical routes across merged groups."""
    overrides = NAMING_OVERRIDES.get(collection_name, {})
    shortened_groups = set()
    superseded = SUPERSEDED_ROUTES.get(collection_name, {})
    available = {(e['method'], e['path']) for f in folders for e in f['endpoints']}
    merged = {}
    for folder in folders:
        source_group = folder['group']
        for endpoint in folder['endpoints']:
            ep = dict(endpoint)
            key = (source_group, ep['method'], ep['path'])
            if key in superseded:
                if superseded[key] not in available:
                    raise ValueError(f"Missing replacement for {collection_name} {key}")
                continue
            group, command, aliases = overrides.get(
                key, (source_group, ep['command'], ()))
            ep['command'] = command
            ep['aliases'] = list(aliases)
            if command in ('get-id', 'delete-id', 'patch-id', 'update-id'):
                ep['command'] = command[:-3]
                if command in RELEASED_ID_ALIASES.get(collection_name, {}).get(group, ()):
                    ep['aliases'] = list(dict.fromkeys([command, *aliases]))
                shortened_groups.add(group)
            target = merged.setdefault(group, {
                'group': group, 'original_folders': [], 'endpoints': [],
                'aliases': GROUP_ALIASES.get(collection_name, {}).get(group, []),
            })
            for original in folder['original_folders']:
                if original not in target['original_folders']:
                    target['original_folders'].append(original)
            # Only collapse identical routes when deliberately merging groups.
            # Other collections may document distinct request contracts at one URL.
            if group in GROUP_ALIASES.get(collection_name, {}):
                existing = next((e for e in target['endpoints']
                                 if (e['method'], e['path']) == (ep['method'], ep['path'])), None)
                if existing is not None:
                    for alias in [command, *aliases]:
                        if alias != existing['command'] and alias not in existing['aliases']:
                            existing['aliases'].append(alias)
                    continue
            target['endpoints'].append(ep)
    changed_groups = {value[0] for value in overrides.values()} | shortened_groups
    for group in merged.values():
        if group['group'] not in changed_groups:
            continue
        names = set()
        for ep in group['endpoints']:
            for name in [ep['command'], *ep['aliases']]:
                if name in names:
                    raise ValueError(f"Duplicate command or alias: {collection_name} {group['group']} {name}")
                names.add(name)
    return list(merged.values())


def add_supplemental(name, folders, extra_folders):
    """Append hand-maintained folders to a downloaded collection.

    Supplemental collections describe APIs that Cisco has not published in
    Postman. Once a download documents the same method and route, the downloaded
    definition is the one kept.
    """
    published = {(e['method'], e['path'].rstrip('/')) for f in folders for e in f['endpoints']}
    for folder in extra_folders:
        kept = []
        for ep in folder['endpoints']:
            if (ep['method'], ep['path'].rstrip('/')) in published:
                print(f"  {name}: {ep['method']} {ep['path']} is now in the downloaded collection; "
                      "remove it from codegen/supplemental")
                continue
            kept.append(ep)
        if kept:
            folders.append(dict(folder, endpoints=kept))


def load_collections(postman_dir, supplemental_dir):
    """Return raw folders per collection name, with supplemental folders merged in."""
    collections = {}
    for filepath in sorted(glob.glob(os.path.join(postman_dir, "*.postman_collection.json"))):
        name, raw_folders = extract_collection(filepath)
        collections[name] = raw_folders
    # Studio routes end in "/" and are refused without it, so keep the slash.
    for filepath in sorted(glob.glob(os.path.join(supplemental_dir, "*.postman_collection.json"))):
        name, raw_folders = extract_collection(filepath, keep_trailing_slash=True)
        if name not in collections:
            raise ValueError(f"{os.path.basename(filepath)} names collection {name!r}, "
                             "which no downloaded collection has")
        add_supplemental(name, collections[name], raw_folders)
    return collections


# ── OpenAPI ──────────────────────────────────────────────────────────

def by_name(items):
    return {i['name'].lower(): i for i in items}


def enrich(pm, oas):
    """Take a Postman endpoint's request from its OpenAPI operation.

    The OpenAPI operation gives the descriptions, and adds the parameters,
    headers and body fields Postman leaves out. Postman's names, summary, list
    example and body example stay, and so does everything it has that the
    operation lacks, so no existing flag changes or goes away."""
    if oas['description'].strip():
        pm['description'] = oas['description']
        pm['scopes'] = list(dict.fromkeys(pm['scopes'] + oas['scopes']))
    for kind in ('path_params', 'query_params', 'extra_headers'):
        theirs = by_name(oas[kind])
        for p in pm[kind]:
            if theirs.get(p['name'].lower(), {}).get('description', '').strip():
                p['description'] = theirs[p['name'].lower()]['description']
        if kind != 'path_params':
            ours = by_name(pm[kind])
            pm[kind] += [dict(p) for p in oas[kind] if p['name'].lower() not in ours]
    if not pm['has_body']:
        if oas['has_body']:
            for key in ('has_body', 'body_fields', 'complex_body', 'body_example'):
                if key in oas:
                    pm[key] = oas[key]
    elif oas['has_body'] and not pm['complex_body']:
        ours = by_name(pm['body_fields'])
        pm['body_fields'] += [dict(f) for f in oas['body_fields'] if f['name'].lower() not in ours]
    if pm.get('example_list') is None and oas.get('example_list') is not None:
        pm['example_list'] = oas['example_list']
    for key in ('form', 'accept', 'content_type', 'facts', 'facts_evidence', 'body_facts', 'answer_facts'):
        if key in oas:
            pm[key] = oas[key]


def merge_openapi(name, folders, doc):
    """Enrich each endpoint of a collection's folders from its OpenAPI operation.

    Returns the operations Postman does not have, as (tag, endpoint), and the
    tag of each route both have. Contact Center keeps one version of a route, so
    an operation for another version of a route Postman has is not added, and of
    a route only OpenAPI has only the latest version is."""
    is_cc = 'contact center' in name.lower()
    operations = {}
    for tag, ep in openapi_spec.operations(doc):
        unknown = [p for p in ep.get('object_query', []) if p != ep.get('facts', {}).get('x-webex-body-in-query')]
        if unknown:
            raise SystemExit(f"{name} {ep['method']} {ep['path']}: the query parameter {unknown[0]} is an object; "
                             'say what it is with x-webex-body-in-query in codegen/overlays')
        operations.setdefault(openapi_spec.route_key(ep['method'], ep['path']), (tag, ep))
    tags = {}
    versions = {}
    for folder in folders:
        for pm in folder['endpoints']:
            key = openapi_spec.route_key(pm['method'], pm['path'])
            versions.setdefault(dedup_version_key(dict(pm, path=key.split(' ', 1)[1])), pm['version'])
            if key in operations:
                tag, oas = operations[key]
                if oas.get('stub'):
                    for fact_key in ('facts', 'facts_evidence'):
                        if fact_key in oas:
                            pm[fact_key] = oas[fact_key]
                    continue
                enrich(pm, oas)
                tags[key] = tag
    additions = []
    for key, (tag, ep) in operations.items():
        if key in tags or ep.get('stub'):
            continue
        if is_cc:
            kept = versions.get(dedup_version_key(dict(ep, path=key.split(' ', 1)[1])))
            if kept is not None:
                if ep['version'] > kept:
                    print(f"  {name}: OpenAPI has {ep['method']} {ep['path']}, a later version than "
                          "the collection's; the collection's is kept")
                continue
        additions.append((tag, ep))
    if is_cc:
        latest = {}
        for _, ep in additions:
            vkey = dedup_version_key(ep)
            latest[vkey] = max(latest.get(vkey, ep['version']), ep['version'])
        additions = [(tag, ep) for tag, ep in additions if ep['version'] == latest[dedup_version_key(ep)]]
    return additions, tags


def add_openapi_operations(name, folders, additions, tags):
    """Add the operations only OpenAPI has to a collection's groups.

    An operation whose route a group already has, such as one moved in from
    another collection, is not added. An operation joins the group
    OPENAPI_ROUTE_GROUPS gives its path, else the group its tag names, else the
    group that most routes of its tag are in; a tag with none of these becomes
    a group of its own, and an untagged operation joins the group of the route
    that shares most of its path, else a group named for its first segment.
    NAMING_OVERRIDES can name it, and get-id and its like lose the -id as they
    do for Postman's routes. Its command name never replaces an existing one: a
    name already taken gets -me or -member-id when its path has that segment,
    else a number."""
    group_of = {}
    for folder in folders:
        for ep in folder['endpoints']:
            group_of[openapi_spec.route_key(ep['method'], ep['path'])] = folder
    votes = {}
    for key, tag in tags.items():
        if key in group_of:
            votes.setdefault(tag, Counter())[group_of[key]['group']] += 1
    by_group = {f['group']: f for f in folders}

    def nearest(path):
        segments = path.strip('/').split('/')
        best, length = None, 0
        for key, folder in group_of.items():
            other = key.split(' ', 1)[1].strip('/').split('/')
            shared = next((i for i, (a, b) in enumerate(zip(segments, other)) if a != b), min(len(segments), len(other)))
            if shared > length:
                best, length = folder, shared
        return best

    def new_folder(group, original):
        folder = {'group': group, 'original_folders': [original], 'endpoints': [],
                  'aliases': GROUP_ALIASES.get(name, {}).get(group, [])}
        folders.append(folder)
        by_group[group] = folder
        return folder

    overrides = NAMING_OVERRIDES.get(name, {})
    route_groups = OPENAPI_ROUTE_GROUPS.get(name, {})
    for tag, ep in additions:
        key = openapi_spec.route_key(ep['method'], ep['path'])
        if key in group_of:
            continue
        group = next((g for prefix, g in route_groups.items() if ep['path'].startswith(prefix)), None)
        if group is None and tag:
            group = resolve_folder(normalize_folder(tag))
        if group in by_group:
            folder = by_group[group]
        elif tag in votes:
            folder = by_group[votes[tag].most_common(1)[0][0]]
        elif tag:
            folder = new_folder(group, tag)
        else:
            folder = nearest(ep['path'])
            if folder is None:
                first = ep['path'].strip('/').split('/')[0]
                group = resolve_folder(normalize_folder(first))
                folder = by_group.get(group) or new_folder(group, first)
        override = overrides.get((folder['group'], ep['method'], ep['path']))
        if override:
            group, command, aliases = override
            folder = by_group[group]
        else:
            command, aliases = normalize_endpoint(ep['original_name'], folder['group']), ()
        if command in ('get-id', 'delete-id', 'patch-id', 'update-id'):
            command = command[:-3]
        taken = {n for e in folder['endpoints'] for n in [e['command'], *e.get('aliases', [])]}
        segments = ep['path'].split('/')
        candidates = [command] + [f'{command}-{suffix}' for segment, suffix in (('me', 'me'), ('{memberId}', 'member-id'))
                                  if segment in segments and not folder['group'].endswith('-' + suffix)
                                  and not command.endswith('-' + suffix)]
        unique = next((c for c in candidates if c not in taken), None)
        n = 1
        while unique is None or unique in taken:
            n += 1
            unique = f'{command}-{n}'
        if override and unique != command:
            raise ValueError(f"{name} {group} {command}: the override's name is taken")
        folder['endpoints'].append(dict(ep, command=unique, aliases=list(aliases)))
        group_of[key] = folder


def main():
    collections = load_collections(os.path.join(SCRIPT_DIR, "postman"),
                                   os.path.join(SCRIPT_DIR, "supplemental"))
    if not collections:
        print("No Postman collection files found.")
        return

    result = {}
    openapi_only = {}
    for name, raw_folders in collections.items():
        doc = openapi_spec.load(name)
        if doc:
            overlays.prepare(doc, openapi_spec.SPEC_FILES[name], [ep for f in raw_folders for ep in f['endpoints']])
        openapi_only[name] = merge_openapi(name, raw_folders, doc) if doc else ([], {})
        folders = merge_folders(raw_folders)
        result[name] = apply_naming_overrides(name, folders)

    for (source, group), destination in COLLECTION_MOVES.items():
        moved = [g for g in result[source] if g['group'] == group]
        if any(g['group'] == group for g in result[destination]):
            raise ValueError(f"Destination group already exists: {destination} {group}")
        result[source] = [g for g in result[source] if g['group'] != group]
        result[destination].extend(moved)

    # After the moves, so an operation can join a group moved into its area.
    for name, (additions, tags) in openapi_only.items():
        add_openapi_operations(name, result[name], additions, tags)
        print(f"{name}: {len(result[name])} groups, {sum(len(f['endpoints']) for f in result[name])} endpoints")

    output_path = os.path.join(SCRIPT_DIR, "api_spec.json")
    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"\nOutput written to: {output_path}")


if __name__ == "__main__":
    main()
