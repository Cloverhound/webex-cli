#!/usr/bin/env python3
"""Compare the Postman collections with the OpenAPI specs, area by area.

Prints a Markdown report: how many routes each source has, the routes only one
of them has, and how many shared routes disagree on query parameters or body
fields. With --json PATH it also writes every difference found.

Usage: python3 compare_sources.py [--json report.json]
"""

import argparse
import collections
import glob
import json
import os
import re

import openapi_spec
import overlays

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def flatten(value, prefix='', depth=0, out=None):
    """The dotted paths of an example body's fields, to a depth of four."""
    out = set() if out is None else out
    if depth > 4:
        return out
    if isinstance(value, dict):
        for k, v in value.items():
            path = f'{prefix}.{k}' if prefix else k
            out.add(path)
            flatten(v, path, depth + 1, out)
    elif isinstance(value, list) and value:
        flatten(value[0], prefix + '[]', depth + 1, out)
    return out


def postman_body(body):
    """An example body's fields; placeholders such as <string> are replaced so it parses."""
    if not body or body.get('mode') != 'raw':
        return set()
    text = re.sub(r'"<[^">]+>"', '"x"', body.get('raw') or '')
    text = re.sub(r'<[^<>"]+>', '"x"', text)
    text = re.sub(r'\{\{[^}]+\}\}', 'x', text)
    try:
        return flatten(json.loads(text))
    except ValueError:
        return set()


def walk(items):
    for item in items:
        if 'item' in item:
            yield from walk(item['item'])
        elif 'request' in item:
            yield item


def postman_routes(path):
    """Each route of a collection: its requests' names, query parameters and body fields."""
    with open(path) as f:
        doc = json.load(f)
    routes = {}
    for item in walk(doc['item']):
        request = item['request']
        url = request.get('url') or {}
        route = '/' + '/'.join(url.get('path') or []) if isinstance(url, dict) else url.split('?')[0]
        key = openapi_spec.route_key(request.get('method', 'GET'), route)
        entry = routes.setdefault(key, {'name': item.get('name', ''), 'query': set(), 'body': set()})
        if isinstance(url, dict):
            entry['query'] |= {q['key'] for q in url.get('query') or [] if q.get('key')}
        entry['body'] |= postman_body(request.get('body'))
    return doc['info']['name'], routes


def schema_fields(doc, schema, prefix='', depth=0, out=None, rules=None):
    """A schema's dotted field paths, and how often each rule keyword appears."""
    out = set() if out is None else out
    rules = collections.Counter() if rules is None else rules
    schema = openapi_spec.resolve(doc, schema)
    if depth > 4:
        return out, rules
    for key in ('allOf', 'oneOf', 'anyOf'):
        for member in schema.get(key) or []:
            schema_fields(doc, member, prefix, depth, out, rules)
    if schema.get('type') == 'array' or 'items' in schema:
        schema_fields(doc, schema.get('items') or {}, prefix + '[]', depth + 1, out, rules)
    required = set(schema.get('required') or [])
    for name, prop in (schema.get('properties') or {}).items():
        path = f'{prefix}.{name}' if prefix else name
        out.add(path)
        resolved = openapi_spec.resolve(doc, prop)
        rules.update(k for k in ('enum', 'pattern', 'maxLength', 'minLength', 'minimum', 'maximum', 'format', 'default')
                     if k in resolved)
        if name in required:
            rules['required'] += 1
        schema_fields(doc, prop, path, depth + 1, out, rules)
    return out, rules


def openapi_routes(doc):
    """Each operation of a spec: its summary, query parameters and body fields."""
    routes, rules = {}, collections.Counter()
    for path, item in doc.get('paths', {}).items():
        for method in openapi_spec.HTTP_METHODS:
            op = item.get(method)
            if op is None:
                continue
            params = openapi_spec.parameters(doc, op, item)
            schema = openapi_spec.json_body_schema(doc, op)
            fields, op_rules = schema_fields(doc, schema) if schema is not None else (set(), collections.Counter())
            rules.update(op_rules)
            routes[openapi_spec.route_key(method, path)] = {
                'name': openapi_spec.summary(op), 'query': {p['name'] for p in params if p['in'] == 'query'},
                'body': fields, 'deprecated': bool(op.get('deprecated')),
            }
    return routes, rules


def untested_content_types(doc, overlay):
    """The routes whose body is sent as the type the spec documents, with no
    tested x-webex-content-type in the overlay, as 'METHOD path: type'."""
    tested = set()
    for action in (overlay or {}).get('actions', []):
        if 'x-webex-content-type' in action.get('update', {}):
            keys = overlays.parse_target(action['target'])
            if len(keys) == 3 and keys[0] == 'paths':
                tested.add((keys[2], keys[1]))
    return [f'{method.upper()} {path}: {content_type}'
            for path, item in doc.get('paths', {}).items() for method in openapi_spec.HTTP_METHODS
            if method in item and (method, path) not in tested
            and (content_type := openapi_spec.documented_content_type(doc, item[method]))]


def compare(postman_dir, spec_dir, overlay_dir=overlays.OVERLAY_DIR):
    report = {}
    for path in sorted(glob.glob(os.path.join(postman_dir, '*.postman_collection.json'))):
        name, postman = postman_routes(path)
        doc = openapi_spec.load(name, spec_dir)
        if doc is None:
            continue
        untested = untested_content_types(doc, overlays.load(openapi_spec.SPEC_FILES[name], overlay_dir))
        oas, rules = openapi_routes(doc)
        shared = sorted(set(postman) & set(oas))
        differences = []
        for key in shared:
            p, o = postman[key], oas[key]
            entry = {k: sorted(v) for k, v in (
                ('query_only_postman', p['query'] - o['query']), ('query_only_openapi', o['query'] - p['query']),
                ('body_only_postman', p['body'] - o['body']), ('body_only_openapi', o['body'] - p['body'])) if v}
            if entry:
                differences.append(dict(route=key, **entry))
        report[name] = {
            'postman': len(postman), 'openapi': len(oas), 'shared': len(shared),
            'only_postman': [f'{k}  [{postman[k]["name"]}]' for k in sorted(set(postman) - set(oas))],
            'only_openapi': [f'{k}  [{oas[k]["name"]}]' for k in sorted(set(oas) - set(postman))],
            'deprecated_in_openapi': sum(1 for v in oas.values() if v['deprecated']),
            'rule_keywords': dict(rules.most_common()),
            'differences': differences,
            'untested_content_types': untested,
        }
    return report


def markdown(report):
    lines = ['| Area | Postman routes | OpenAPI operations | Shared | Only Postman | Only OpenAPI | Shared, differing |',
             '|---|---|---|---|---|---|---|']
    for name, r in report.items():
        lines.append(f'| {name} | {r["postman"]} | {r["openapi"]} | {r["shared"]} | {len(r["only_postman"])} '
                     f'| {len(r["only_openapi"])} | {len(r["differences"])} |')
    for name, r in report.items():
        if r['only_postman']:
            lines += ['', f'<details><summary>{name}: routes only Postman has ({len(r["only_postman"])})</summary>', '']
            lines += [f'- `{k}`' for k in r['only_postman']] + ['', '</details>']
    untested = [(name, route) for name, r in report.items() for route in r['untested_content_types']]
    if untested:
        lines += ['', 'Bodies sent as the type the spec documents, which no live test has confirmed '
                      '(add `x-webex-content-type` in `codegen/overlays` once tested):', '']
        lines += [f'- {name}: `{route}`' for name, route in untested]
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--json', help='also write every difference to this file')
    args = parser.parse_args()
    report = compare(os.path.join(SCRIPT_DIR, 'postman'), openapi_spec.SPEC_DIR)
    if args.json:
        with open(args.json, 'w') as f:
            json.dump(report, f, indent=1)
    print(markdown(report))


if __name__ == '__main__':
    main()
