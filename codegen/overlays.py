"""Apply the API facts in codegen/overlays/ to the OpenAPI specs.

Each file there is an OpenAPI Overlay 1.0 document for one spec file. Every
action sets one fact and says in x-webex-evidence how it was found; see
codegen/overlays/README.md for the vocabulary and the evidence rules.

A route only Postman has gets an empty operation in the spec, marked
x-webex-source: postman, before the overlay is applied, so a fact can be about
any route the CLI has.
"""

import copy
import json
import os
import re

from openapi_spec import EVIDENCE_OF, HTTP_METHODS, SOURCE, route_key

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OVERLAY_DIR = os.path.join(SCRIPT_DIR, 'overlays')

EVIDENCE_KINDS = {'live-probe', 'docs', 'production'}

# The test organizations evidence names, by label. Which real organization each
# label is stays out of the repository.
ORG_LABELS = {'dev', 'partner'}

STUB = SOURCE

_SEGMENT = re.compile(r"""\.([A-Za-z_$][\w$-]*)|\['((?:[^'\\]|\\.)*)'\]|\[(\d+)\]""")


def parse_target(target):
    """The keys a target names, from the root. Targets are RFC 9535 normalized
    paths: $ followed by name selectors and array indexes, so each names exactly
    one node. Raises ValueError for anything else."""
    if not target.startswith('$'):
        raise ValueError(f'target {target!r} does not start with $')
    keys, pos = [], 1
    while pos < len(target):
        m = _SEGMENT.match(target, pos)
        if m is None:
            raise ValueError(f'target {target!r}: only names and array indexes are supported, at {target[pos:]!r}')
        name, quoted, index = m.groups()
        if name is not None:
            keys.append(name)
        elif quoted is not None:
            keys.append(re.sub(r'\\(.)', r'\1', quoted))
        else:
            keys.append(int(index))
        pos = m.end()
    return keys


def select(doc, keys):
    """The node keys name, or None when there is none."""
    node = doc
    for key in keys:
        if isinstance(key, int):
            if not isinstance(node, list) or key >= len(node):
                return None
        elif not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


# Objects whose keys are names, such as a schema's properties: evidence is never
# recorded in one, where it would read as one of the names.
NAME_MAPS = {'paths', 'properties', 'schemas', 'content', 'responses', 'requestBodies', 'parameters', 'x-webex-errors'}


def merge(node, update, ref=None, holder=None):
    """Merge update into the object node: objects are merged key by key, and any
    other value replaces the one it names. With ref, each key the update sets is
    recorded under EVIDENCE_OF in the object that holds it, so a fact can say
    how it was found; a required list records only the names it adds. holder is
    the key node is held under."""
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(node.get(key), dict):
            merge(node[key], value, ref, key)
            continue
        old = node.get(key)
        node[key] = copy.deepcopy(value)
        if ref is None:
            continue
        if holder not in NAME_MAPS:
            record(node, key, value, old, ref)
        mark(node[key], ref, key)


def record(node, key, value, old, ref):
    if key == 'required' and isinstance(value, list):
        for name in value:
            if name not in (old or []):
                node.setdefault(EVIDENCE_OF, {})[f'required:{name}'] = ref
    else:
        node.setdefault(EVIDENCE_OF, {})[key] = ref


def mark(value, ref, holder=None):
    """Record ref as the evidence of every key in the objects within value,
    which is held under the key holder."""
    if isinstance(value, list):
        for item in value:
            mark(item, ref, holder)
    elif isinstance(value, dict):
        for key, inner in list(value.items()):
            if key == EVIDENCE_OF:
                continue
            if holder not in NAME_MAPS:
                record(value, key, inner, None, ref)
            mark(inner, ref, key)


def evidence_ref(action):
    """How an action's fact was found, as a fact cites it: its probe script's
    path in the repository, else its source."""
    evidence = action['x-webex-evidence']
    return f"codegen/overlays/{evidence['probe']}" if evidence.get('probe') else evidence['source']


def evidence_error(action):
    """What is wrong with an action's evidence, or None."""
    evidence = action.get('x-webex-evidence')
    if not isinstance(evidence, dict):
        return 'has no x-webex-evidence'
    if evidence.get('kind') not in EVIDENCE_KINDS:
        return f"x-webex-evidence kind must be one of {', '.join(sorted(EVIDENCE_KINDS))}"
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(evidence.get('date', ''))):
        return 'x-webex-evidence needs a date, as YYYY-MM-DD'
    if not (evidence.get('probe') or evidence.get('source')):
        return 'x-webex-evidence needs a probe script or a source'
    if evidence.get('probe'):
        orgs = evidence.get('org')
        orgs = orgs if isinstance(orgs, list) else [orgs]
        if not orgs or any(o not in ORG_LABELS for o in orgs):
            return f"a probe's x-webex-evidence needs an org, or a list of them: {', '.join(sorted(ORG_LABELS))}"
        if not os.path.exists(os.path.join(OVERLAY_DIR, evidence['probe'])):
            return f"x-webex-evidence probe {evidence['probe']} does not exist"
    return None


def apply(doc, overlay):
    """Apply an overlay's actions to doc in place. Raises ValueError listing every
    action that has no evidence, or whose target matches nothing."""
    errors = []
    for i, action in enumerate(overlay.get('actions', [])):
        label = f"action {i + 1} ({action.get('target', '')})"
        problem = evidence_error(action)
        if problem:
            errors.append(f'{label} {problem}')
            continue
        try:
            keys = parse_target(action.get('target', ''))
        except ValueError as e:
            errors.append(f'{label}: {e}')
            continue
        if action.get('remove'):
            parent = select(doc, keys[:-1])
            if keys and isinstance(parent, dict) and keys[-1] in parent:
                del parent[keys[-1]]
            elif keys and isinstance(parent, list) and isinstance(keys[-1], int) and keys[-1] < len(parent):
                del parent[keys[-1]]
            else:
                errors.append(f'{label} matches nothing')
            continue
        node = select(doc, keys)
        if not isinstance(node, dict):
            errors.append(f'{label} matches no object')
            continue
        merge(node, action.get('update', {}), evidence_ref(action))
    if errors:
        raise ValueError('\n'.join(errors))


def add_stubs(doc, endpoints):
    """Give doc an empty operation, marked as Postman's, for each endpoint whose
    route it lacks. It goes in the path item whose path matches the endpoint's
    apart from parameter names, else in a new path item under Postman's path."""
    paths = doc.setdefault('paths', {})
    routes = {route_key(m, p) for p, item in paths.items() for m in HTTP_METHODS if m in item}
    items = {route_key('GET', p): p for p in paths}
    for ep in endpoints:
        if route_key(ep['method'], ep['path']) in routes:
            continue
        path = items.setdefault(route_key('GET', ep['path']), ep['path'])
        paths.setdefault(path, {})[ep['method'].lower()] = {STUB: 'postman'}
        routes.add(route_key(ep['method'], ep['path']))


def load(spec_file, overlay_dir=OVERLAY_DIR):
    """The overlay for a spec file, or None when it has none."""
    path = os.path.join(overlay_dir, spec_file)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        overlay = json.load(f)
    if overlay.get('extends') != spec_file:
        raise ValueError(f'{path}: extends must be {spec_file}')
    return overlay


def prepare(doc, spec_file, endpoints, overlay_dir=OVERLAY_DIR):
    """doc with stubs for endpoints it lacks and its overlay applied."""
    add_stubs(doc, endpoints)
    overlay = load(spec_file, overlay_dir)
    if overlay:
        try:
            apply(doc, overlay)
        except ValueError as e:
            raise SystemExit(f'codegen/overlays/{spec_file}:\n{e}')
    return doc


def document_facts(spec_file, overlay_dir=OVERLAY_DIR):
    """The facts an overlay sets on its spec as a whole, such as x-webex-errors."""
    overlay = load(spec_file, overlay_dir)
    facts = {}
    for action in (overlay or {}).get('actions', []):
        if action.get('target') == '$':
            merge(facts, {k: v for k, v in action.get('update', {}).items() if k.startswith('x-webex-')})
    return facts
