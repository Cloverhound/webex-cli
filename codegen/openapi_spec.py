"""Read the Webex OpenAPI specs into endpoints of the shape extract_api_spec.py uses.

The specs are downloaded by download_specs.py into codegen/openapi/. An
endpoint read here has the same keys as one read from a Postman request, so
extract_api_spec.py can take either.
"""

import json
import os
import re

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SPEC_DIR = os.path.join(SCRIPT_DIR, 'openapi')

# Collection name used throughout codegen → spec file in public-spec/
SPEC_FILES = {
    'Webex Admin': 'webex-admin.json',
    'Webex Cloud Calling': 'webex-cloud-calling.json',
    'Webex Contact Center': 'webex-contact-center.json',
    'Webex Device': 'webex-device.json',
    'Webex Meetings': 'webex-meeting.json',
    'Webex Messaging': 'webex-messaging.json',
}

HTTP_METHODS = ('get', 'post', 'put', 'patch', 'delete')

# Keys codegen/overlays.py adds: the marker of a route only Postman has, and the
# evidence of each key an overlay set in an object.
SOURCE = 'x-webex-source'
EVIDENCE_OF = 'x-webex-evidence-of'

# Headers the HTTP client sets itself; never flags.
STANDARD_HEADERS = {'content-type', 'accept', 'authorization'}

# The specs mark most whole-number fields as plain "number"; only an explicit
# float/double format means fractional values are expected.
SCALAR_TYPES = {'string': 'string', 'integer': 'int64', 'number': 'int64', 'boolean': 'bool'}
FRACTIONAL_FORMATS = {'float', 'double'}


def route_key(method, path):
    """A route's key for matching across sources: the method and the path with
    every parameter written {} and no trailing slash."""
    segments = []
    for s in path.strip('/').split('/'):
        s = re.sub(r'\{\{[^}]+\}\}', '{}', s)
        s = re.sub(r'\{[^}]+\}', '{}', s)
        s = re.sub(r'^:[A-Za-z_]\w*', '{}', s)
        segments.append(s)
    return method.upper() + ' /' + '/'.join(segments)


def load(collection_name, spec_dir=SPEC_DIR):
    """The OpenAPI document for a collection, or None when it has no spec."""
    filename = SPEC_FILES.get(collection_name)
    if filename is None:
        return None
    path = os.path.join(spec_dir, filename)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


# ── Schemas ──────────────────────────────────────────────────────────

def resolve(doc, node):
    """Follow local $ref pointers until reaching a concrete node."""
    seen = set()
    while isinstance(node, dict) and '$ref' in node:
        ref = node['$ref']
        if ref in seen or not ref.startswith('#/'):
            return {}
        seen.add(ref)
        node = doc
        for part in ref[2:].split('/'):
            node = node.get(part.replace('~1', '/').replace('~0', '~'), {}) if isinstance(node, dict) else {}
    return node if isinstance(node, dict) else {}


def object_properties(doc, schema):
    """An object schema's properties, including those of its allOf members."""
    schema = resolve(doc, schema)
    props = {}
    for member in schema.get('allOf', []):
        props.update(object_properties(doc, member))
    props.update(schema.get('properties', {}))
    return props


def is_object_schema(doc, schema):
    schema = resolve(doc, schema)
    if schema.get('type') == 'object' or 'properties' in schema or 'additionalProperties' in schema:
        return True
    return any(is_object_schema(doc, m) for m in schema.get('allOf', []))


def field_type(doc, schema):
    """A property's flag type, or None when only --body can give it."""
    schema = resolve(doc, schema)
    if 'oneOf' in schema or 'anyOf' in schema:
        return None
    members = schema.get('allOf', [])
    if members:
        # allOf commonly wraps a single $ref (an enum) to attach a description.
        if is_object_schema(doc, schema) or len(members) != 1:
            return None
        return field_type(doc, members[0])
    kind = schema.get('type')
    if kind == 'array':
        return None if field_type(doc, schema.get('items', {})) is None else '[]string'
    if kind == 'object' or 'properties' in schema or 'additionalProperties' in schema:
        return None
    if kind == 'number' and schema.get('format') in FRACTIONAL_FORMATS:
        return 'float64'
    return SCALAR_TYPES.get(kind, 'string')


def body_properties(doc, schema):
    """A JSON body's top-level properties, and whether it can have others.

    A body that is only a choice of objects (oneOf or anyOf) gives the
    properties every choice has with the same flag type. Returns (None, True)
    when the body is not an object."""
    own = object_properties(doc, schema)
    choices = resolve(doc, schema).get('oneOf') or resolve(doc, schema).get('anyOf') or []
    if own or not choices:
        return (own, False) if is_object_schema(doc, schema) else (None, True)
    if not all(is_object_schema(doc, c) for c in choices):
        return None, True
    each = [object_properties(doc, c) for c in choices]
    shared = {name: prop for name, prop in each[0].items()
              if all(name in other and field_type(doc, other[name]) == field_type(doc, prop) for other in each[1:])}
    return shared, any(set(props) - set(shared) for props in each)


def body_fields(doc, schema):
    """A JSON body schema's top-level scalar properties as flag fields.

    Returns (fields, complex_body): complex_body is True when part of the body
    needs --body; a body with no scalar field at all has no fields."""
    props, has_complex = body_properties(doc, schema)
    if props is None:
        return [], True
    fields = []
    for name, prop in props.items():
        if resolve(doc, prop).get('readOnly'):
            continue
        go_type = field_type(doc, prop)
        if go_type is None:
            has_complex = True
            continue
        fields.append({'name': name, 'type': go_type})
    if not fields and has_complex:
        return [], True
    return fields, has_complex


def object_choices(doc, schema):
    """An object schema's oneOf or anyOf choices, else those of its allOf members."""
    schema = resolve(doc, schema)
    choices = schema.get('oneOf') or schema.get('anyOf')
    if choices:
        return choices
    for member in schema.get('allOf', []):
        choices = object_choices(doc, member)
        if choices:
            return choices
    return []


def placeholder(doc, schema, depth=0):
    """An example value for a schema, in the collections' style: "<string>" for a
    type, or an enum's first value."""
    schema = resolve(doc, schema)
    if depth > 6:
        return {}
    choices = schema.get('oneOf') or schema.get('anyOf') or []
    if choices and not object_properties(doc, schema):
        return placeholder(doc, choices[0], depth + 1)
    if is_object_schema(doc, schema):
        # Beside an object's own properties, a choice constrains them and can
        # require more; the first choice's other properties are shown so the
        # example is valid.
        props = dict(object_properties(doc, schema))
        choices = object_choices(doc, schema)
        for name, prop in (object_properties(doc, choices[0]) if choices else {}).items():
            props.setdefault(name, prop)
        return {name: placeholder(doc, prop, depth + 1)
                for name, prop in props.items()
                if not resolve(doc, prop).get('readOnly')}
    members = schema.get('allOf', [])
    if len(members) == 1:
        return placeholder(doc, members[0], depth + 1)
    if schema.get('enum'):
        return schema['enum'][0]
    kind = schema.get('type')
    if kind == 'array':
        return [placeholder(doc, schema.get('items', {}), depth + 1)]
    if kind == 'number' and schema.get('format') in FRACTIONAL_FORMATS:
        return '<number>'
    return {'integer': '<integer>', 'number': '<integer>', 'boolean': '<boolean>'}.get(kind, '<string>')


def body_facts(doc, schema):
    """What a JSON body schema says about its fields, with codegen/overlays'
    facts applied: the paths of the fields a write needs, and the fields that are
    read-only, must not be null, have a way to clear them, or take fewer values
    on a write than reads return, match a pattern, or cannot change. A path is
    field names separated by /, with [] for each item of a list, as webexops
    writes it. A fact an overlay set carries its evidence: requiredEvidence by
    path, and each field's evidence by fact."""
    required, required_evidence, fields = [], {}, []

    def names_required(schema):
        """The names a schema and its allOf members require, each with the
        evidence of the overlay that added it, or None."""
        return [(n, m.get(EVIDENCE_OF, {}).get(f'required:{n}'))
                for m in [schema] + [resolve(doc, m) for m in schema.get('allOf', [])] for n in m.get('required', [])]

    def evidence(prop, target, key):
        return prop.get(EVIDENCE_OF, {}).get(key) or target.get(EVIDENCE_OF, {}).get(key)

    def walk(node, prefix, depth, seen):
        ref = node.get('$ref') if isinstance(node, dict) else None
        if depth > 8 or (ref is not None and ref in seen):
            return
        seen = seen | {ref} if ref is not None else seen
        node = resolve(doc, node)
        members = [node] + [resolve(doc, m) for m in node.get('allOf', [])]
        names = names_required(node)
        choices = [[n for n, _ in names_required(resolve(doc, c))] for c in node.get('oneOf') or node.get('anyOf') or []]
        if choices:
            names += [(n, None) for n in choices[0] if all(n in c for c in choices[1:])]
        for name, ref in names:
            # A name with * stands for several, such as externalAttribute1 to 15,
            # which a path cannot name.
            if '*' in name:
                continue
            if prefix + name not in required:
                required.append(prefix + name)
            if ref:
                required_evidence[prefix + name] = ref
        for m in members:
            for name, prop in m.get('properties', {}).items():
                if '*' in name or name == EVIDENCE_OF:
                    continue
                target = resolve(doc, prop)
                facts, found = {}, {}
                for key, ok in (('x-webex-whole', lambda v: v is True), ('x-webex-immutable', lambda v: v is True),
                                ('x-webex-read-as', lambda v: isinstance(v, str) and v)):
                    value = prop.get(key, target.get(key))
                    if value is not None and not ok(value):
                        raise SystemExit(f'{prefix}{name}: {key} {value!r} must be ' +
                                         ('a path' if key == 'x-webex-read-as' else 'true'))
                computed = prop.get('x-webex-computed', target.get('x-webex-computed'))
                read_only = bool(prop.get('readOnly') or target.get('readOnly')) or None
                if computed and read_only:
                    # A tested computed fact says Webex takes the field in a write,
                    # which the spec's readOnly denies.
                    if evidence(prop, target, 'readOnly'):
                        raise SystemExit(f'{prefix}{name} has a tested readOnly and x-webex-computed; drop one')
                    read_only = None
                for key, out, value in (
                        ('readOnly', 'readOnly', read_only),
                        ('writeOnly', 'writeOnly', bool(prop.get('writeOnly') or target.get('writeOnly')) or None),
                        ('x-webex-computed', 'computed', computed),
                        ('x-webex-ref', 'ref', prop.get('x-webex-ref', target.get('x-webex-ref'))),
                        ('x-webex-read-as', 'readAs', prop.get('x-webex-read-as', target.get('x-webex-read-as'))),
                        ('x-webex-omitted', 'omitted', prop.get('x-webex-omitted', target.get('x-webex-omitted'))),
                        ('x-webex-whole', 'whole', prop.get('x-webex-whole', target.get('x-webex-whole')) or None),
                        ('nullable', 'notNull', prop.get('nullable', target.get('nullable')) is False or None),
                        ('x-webex-clear', 'clear', prop.get('x-webex-clear', target.get('x-webex-clear'))),
                        ('x-webex-write-enum', 'writeEnum', prop.get('x-webex-write-enum', target.get('x-webex-write-enum'))),
                        ('pattern', 'pattern', prop.get('pattern', target.get('pattern'))),
                        # An item of a list cannot be matched with its prior read,
                        # so a field in one can't be checked as unchanged.
                        ('x-webex-immutable', 'immutable',
                         None if '[]' in prefix else prop.get('x-webex-immutable', target.get('x-webex-immutable')) or None)):
                    if value is None:
                        continue
                    facts[out] = value
                    if (ref := evidence(prop, target, key)):
                        found[out] = ref
                if facts:
                    entry = dict(path=prefix + name, **facts)
                    if found:
                        entry['evidence'] = found
                    fields.append(entry)
                if target.get('type') == 'array':
                    walk(target.get('items', {}), f'{prefix}{name}[]/', depth + 1, seen)
                elif object_properties(doc, target) or target.get('allOf'):
                    walk(prop, f'{prefix}{name}/', depth + 1, seen)

    if schema is not None:
        if resolve(doc, schema).get('type') == 'array':
            walk(resolve(doc, schema).get('items', {}), '[]/', 0, frozenset())
        else:
            walk(schema, '', 0, frozenset())
    facts = {'required': required, 'fields': fields}
    if required_evidence:
        facts['requiredEvidence'] = required_evidence
    return facts


# ── Operations ───────────────────────────────────────────────────────

def parameters(doc, op, path_item):
    """Path-item and operation parameters; the operation's win on (name, in)."""
    merged = {}
    for raw in path_item.get('parameters', []) + op.get('parameters', []):
        p = resolve(doc, raw)
        if p.get('name') and p.get('in'):
            merged[(p['name'], p['in'])] = p
    return list(merged.values())


def is_json(media_type):
    return media_type.split(';')[0].strip().endswith('json')


def json_body_schema(doc, op):
    """The request body's JSON schema, or None when it has no JSON body."""
    content = resolve(doc, op.get('requestBody', {})).get('content', {})
    for media_type, media in content.items():
        if is_json(media_type):
            return media.get('schema', {})
    return None


def documented_content_type(doc, op):
    """The JSON type the spec documents for the request body when that is not
    application/json itself, such as application/json-patch+json; else None."""
    content = resolve(doc, op.get('requestBody', {})).get('content', {})
    types = [t.split(';')[0].strip() for t in content]
    if not types or 'application/json' in types:
        return None
    return next((t for t in types if is_json(t)), None)


def is_form_only(doc, op):
    """Whether the request body can only be sent as a multipart form."""
    content = resolve(doc, op.get('requestBody', {})).get('content', {})
    return any(t.startswith('multipart/') for t in content) and not any(is_json(t) for t in content)


def response_accept(doc, op):
    """The Accept header for a route whose successful responses name only types
    other than JSON, such as a file's bytes or plain text; else None. Webex
    refuses such a route with 406 for application/json alone and for */*, and
    answers a failure with a vaguer status when JSON is not accepted too."""
    types = [t.split(';')[0].strip() for code, response in op.get('responses', {}).items() if code.startswith('2')
             for t in resolve(doc, response).get('content', {})]
    if not types or any(is_json(t) or t == '*/*' for t in types):
        return None
    return ', '.join(dict.fromkeys(types + ['application/json']))


def response_list(doc, op):
    """The item array of the first successful response schema, as Postman's
    example_list gives it, or None when that response is not a list."""
    from extract_api_spec import ITEM_KEYS, TOTAL_PAGES, TOTAL_ITEMS
    for code, response in sorted(op.get('responses', {}).items()):
        if not code.startswith('2'):
            continue
        content = resolve(doc, response).get('content', {})
        schema = next((m.get('schema', {}) for t, m in content.items() if t.split(';')[0].endswith('json')), None)
        if schema is None:
            return None
        schema = resolve(doc, schema)
        if schema.get('type') == 'array':
            return {'items': ''}
        props = object_properties(doc, schema)
        arrays = [k for k, v in props.items() if resolve(doc, v).get('type') == 'array' and k != 'schemas']
        items = next((k for k in ITEM_KEYS if k in arrays), arrays[0] if len(arrays) == 1 else None)
        if items is None:
            return None
        shape = {'items': items}
        for kind, paths in (('totalPages', TOTAL_PAGES), ('totalItems', TOTAL_ITEMS)):
            for path in paths:
                head, _, tail = path.partition('.')
                node = props.get(head)
                if node is not None and tail:
                    node = object_properties(doc, node).get(tail)
                if node is not None and resolve(doc, node).get('type') in ('integer', 'number'):
                    shape[kind] = path
                    break
        return shape
    return None


def summary(op):
    """An operation's title, which command names are made from."""
    if op.get('summary'):
        return op['summary'].strip()
    return re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', op.get('operationId', '')).strip()


def endpoint(doc, path, method, op, path_item):
    """An endpoint read from one OpenAPI operation."""
    from extract_api_spec import extract_scopes
    params = parameters(doc, op, path_item)
    path_params = [{'name': p['name'], 'description': p.get('description', '')}
                   for p in params if p['in'] == 'path']
    declared = {p['name'] for p in path_params}
    for name in re.findall(r'\{([^}]+)\}', path):
        if name not in declared:
            path_params.append({'name': name, 'description': ''})
            declared.add(name)
    # Some Contact Center writes document their JSON body as one object-typed query
    # parameter. It is no query flag; x-webex-body-in-query says what it is.
    object_query = [p['name'] for p in params if p['in'] == 'query' and is_object_schema(doc, p.get('schema', {}))]
    query_params = [{'name': p['name'], 'description': p.get('description', '')}
                    for p in params if p['in'] == 'query' and p['name'] not in object_query]
    extra_headers = [{'name': p['name'], 'description': p.get('description', '')}
                     for p in params if p['in'] == 'header' and p['name'].lower() not in STANDARD_HEADERS]
    schema = json_body_schema(doc, op)
    if schema is None and op.get('x-webex-body-in-query') in object_query:
        schema = next(p.get('schema', {}) for p in params if p['name'] == op['x-webex-body-in-query'])
    fields, complex_body = body_fields(doc, schema) if schema is not None else ([], False)
    description = op.get('description') or ''
    codes = sorted(int(c) for c in op.get('responses', {}) if c.isdigit() and c.startswith('2'))
    version = next((int(s[1:]) for s in path.split('/') if re.fullmatch(r'v\d+', s)), 0)
    ep = {
        'original_name': summary(op),
        'method': method.upper(),
        'path': path,
        'version': version,
        'path_params': path_params,
        'query_params': query_params,
        'body_fields': fields,
        'complex_body': complex_body,
        'has_body': schema is not None,
        'description': description,
        'scopes': extract_scopes(description),
        'response_code': codes[0] if codes else None,
        'example_list': response_list(doc, op) if method.upper() == 'GET' else None,
        'extra_headers': extra_headers,
    }
    if complex_body:
        ep['body_example'] = json.dumps(placeholder(doc, schema), indent=2, ensure_ascii=False)
    if is_form_only(doc, op):
        ep['form'] = True
    accept = response_accept(doc, op)
    if accept:
        ep['accept'] = accept
    content_type = documented_content_type(doc, op)
    if content_type:
        ep['content_type'] = content_type
    if object_query:
        ep['object_query'] = object_query
    facts = body_facts(doc, schema)
    if facts['required'] or facts['fields']:
        ep['body_facts'] = facts
    answer = answer_facts(doc, op)
    if answer:
        ep['answer_facts'] = answer
    return ep


def answer_schema(doc, op):
    """The JSON schema of the first successful answer that has one, or None: a
    route can answer 204 with no body or 207 with one. Contact Center documents
    its JSON answers as */*."""
    for code, response in sorted(op.get('responses', {}).items()):
        if code.startswith('2'):
            content = resolve(doc, response).get('content', {})
            schema = next((m.get('schema') for t, m in content.items()
                           if (is_json(t) or t == '*/*') and m.get('schema')), None)
            if schema is not None:
                return schema
    return None


def answer_facts(doc, op):
    """The references in the fields of an operation's JSON answer, as body_facts
    gives them, or []."""
    schema = answer_schema(doc, op)
    if schema is None:
        return []
    return [{k: v for k, v in dict(f, evidence={r: e for r, e in f.get('evidence', {}).items() if r == 'ref'}).items()
             if k in ('path', 'ref') or (k == 'evidence' and v)}
            for f in body_facts(doc, schema)['fields'] if f.get('ref')]


def operations(doc):
    """Every operation in a spec, as (tag, endpoint), in document order. An
    endpoint carries its operation's facts from codegen/overlays as facts, and a
    route only Postman has, which the spec holds only for its facts, is marked
    stub."""
    for path, path_item in doc.get('paths', {}).items():
        for method in HTTP_METHODS:
            op = path_item.get(method)
            if op is None:
                continue
            facts = {k: v for k, v in op.items() if k.startswith('x-webex-') and k not in (SOURCE, EVIDENCE_OF)}
            if op.get(SOURCE) == 'postman':
                ep = {'method': method.upper(), 'path': path, 'stub': True}
            else:
                ep = endpoint(doc, path, method, op, path_item)
            if facts:
                ep['facts'] = facts
                ep['facts_evidence'] = {k: v for k, v in op.get(EVIDENCE_OF, {}).items() if k in facts}
            yield (op.get('tags') or [''])[0], ep
