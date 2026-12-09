"""Notes on operations, for what the Postman collections leave out or get wrong.

Each note is API behaviour seen on a live call that a caller needs to send the
request or read its response correctly: a field another field needs, a body the
example does not show, what a response leaves out. Workflows that join several
commands belong in the skill's handwritten guidance instead.

A note follows its route, like the naming overrides, so a renamed command keeps
it. generate_cli.py puts it in the operation table, which adds it to --help, and
generate_skills.py lists it under the group in the skill's Command Reference.
"""

# collection -> (method, collection path) -> note
OPERATION_NOTES = {
    'Webex Admin': {
        ('PATCH', '/licenses/users'): (
            'Each license is given by its ID: '
            '`{"email": "<email>", "licenses": [{"id": "<license ID>", "operation": "add"}]}`. '
            '`admin licenses list` gives each license\'s ID, name and subscription. An organization '
            'can have more than one subscription of a license, each with its own ID; to use the one '
            'other users have, read their license IDs with `admin people list --email`. '
            'The response can still list the user\'s old licenses, so read the person back to '
            'confirm the change.'
        ),
    },
    'Webex Contact Center': {
        ('GET', '/organization/{orgid}/v2/user'): (
            'A user appears here about 30 seconds after a Contact Center agent license is '
            'assigned, with `contactCenterEnabled` false and no `siteId`, `teamIds`, '
            '`agentProfileId` or `multimediaProfileId`. Set those with `cc users update`.'
        ),
        ('GET', '/organization/{orgid}/user/{id}'): (
            'The record has no `organizationId` field, unlike most Contact Center objects.'
        ),
        ('PUT', '/organization/{orgid}/user/{id}'): (
            'Send the whole record from `cc users get`, with your changes. Setting `contactCenterEnabled` '
            'to true needs `agentCapabilitiesEnabled` or `supervisorCapabilitiesEnabled` set to '
            'true in the same body, or the request fails with 400. `dynamicSkills`, a list of '
            '`{"skillId", "proficiencyValue"}`, replaces all of the user\'s dynamic skills.'
        ),
    },
}


def note_for(collection, method, path):
    """The note on a route, or '' when it has none."""
    return OPERATION_NOTES.get(collection, {}).get((method, path), '')


def unused_notes(spec):
    """The notes whose route no endpoint in the spec has, as 'collection: METHOD path'."""
    routes = {(collection, ep['method'], ep['path'])
              for collection, groups in spec.items() for g in groups for ep in g['endpoints']}
    return [f'{collection}: {method} {path}'
            for collection, notes in OPERATION_NOTES.items() for method, path in notes
            if (collection, method, path) not in routes]
