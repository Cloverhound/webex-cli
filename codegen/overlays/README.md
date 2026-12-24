# API facts

Cisco's OpenAPI specs and Postman collections describe routes, parameters and example bodies. They leave out, or get wrong, behaviour that every program calling Webex has to know: where the organization really goes, which content type a write takes, how to clear a field. Each such fact is recorded here once, against the route or schema it is about, with the evidence it was found on.

Each file is an [OpenAPI Overlay 1.0](https://spec.openapis.org/overlay/v1.0.0.html) document for the spec file its `extends` names, in `codegen/openapi/`. `codegen/overlays.py` applies it before `extract_api_spec.py` combines the spec with the collections. Codegen records each fact on the route's `*Operation` in `sdk/webexops`, and writes the facts `webexapi.Client.Send` acts on for every request into `sdk/webexapi/zz_facts.go`.

## Actions

```json
{
  "target": "$.paths['/people'].post",
  "description": "Creating a person takes the organization only as orgId in the body.",
  "update": {"x-webex-org-in-body": true},
  "x-webex-evidence": {"kind": "live-probe", "date": "2026-12-18", "source": "PR #49"}
}
```

- One action sets one fact and carries the evidence for it.
- A target is `$` followed by names (`.name` or `['name']`) and array indexes: one node, never a wildcard, filter or `..`.
- `update` merges into the node: objects key by key, any other value replaced. `remove: true` deletes the node.
- A target that matches nothing stops codegen. When Cisco renames or removes a route, move or delete its facts.
- A route only Postman has is in the spec as an empty operation under Postman's path, so a fact can name it the same way. A Postman path that matches a spec path apart from parameter names goes under the spec's path.

## Evidence

```json
"x-webex-evidence": {
  "kind": "live-probe",
  "date": "2026-12-20",
  "org": "dev",
  "probe": "probes/calling-clear-with-null.sh",
  "observed": "PUT with \"\" answered 400; PUT with null answered 204 and cleared the field"
}
```

- `kind`: `live-probe` (a live test), `docs` (Cisco documentation; `source` is its URL) or `production` (seen in real use).
- `date`: when the fact was last confirmed.
- `source` or `probe`: where it was found, such as the PR that measured it, or the script in `probes/` that tests it.
- `org`: for a probe, the test organization it was run in, by label, or a list of them: `dev` or `partner`. Organizations are never named or identified here. When organizations disagree, `observed` says what each answered.
- `observed`: briefly, the statuses and error text seen, without IDs, names or other tenant data.

A probe sources `probes/common.sh` and runs the CLI through its `wx`, which names `--user "$WEBEX_PROBE_USER"` and `--organization "$WEBEX_PROBE_ORG"` on every call and refuses to run with `WEBEX_TOKEN` or `WEBEX_REFRESH_TOKEN` set, so a probe writes only to the organization given. It writes only to objects it creates, named `zz-probe-…`, deletes them when it exits, even when it fails, and reports a delete that fails. Every check fails the probe unless Webex answers as the fact says, error text included.

## Facts about sending a request

`Send` and `Operation.Request` act on these.

| Fact | On | Meaning | `Operation` field |
|---|---|---|---|
| `x-webex-org-in-body: true` | operation | The write takes the organization only as `orgId` in its JSON body; `Send` adds it when the body has none. | `OrgInBody` |
| `x-webex-content-type: "<type>"` | operation | The type the body is sent as, tested live. Without one, the JSON type the spec documents is used, else `application/json`. | `ContentType` |
| `x-webex-accept: "<types>"` | operation | The `Accept` header, where the response types the spec gives lead to the wrong one. | `Accept` |
| `x-webex-org-in-answer: "other-orgs"` | GET operation | The answer rightly names other organizations, so it is not checked against the one the request names. | `OtherOrgs` |
| `x-webex-org-in-answer: ["<path>", ...]` | GET operation | Where the answer names its organization, besides the `orgId` fields always read: field names separated by `/` (SCIM's contain dots), with `[]` for each item of a list, such as `Resources[]/meta/organizationId`. | `OrgFields` |
| `x-webex-errors: {"<name>": {...}}` | `$` | An answer Webex gives for an object that is gone (`"means": "gone"`) or for a route that does not exist (`"means": "no-route"`), by `status` and the text its body `contains` or `startsWith`, case ignored. `APIError.MaybeGone` reads them. | — |
| `x-webex-body-in-query: "<parameter>"` | operation | The spec gives the JSON body as this object-typed query parameter. Codegen stops on an object-typed query parameter no fact names. | — |
| `x-webex-notes: "<text>"` | operation | What a caller needs to know that the sources leave out, in one paragraph, for `--help` and the skill's Command Reference. | `Notes` |
| `x-webex-refused: {"list", "name", "message"}` | write operation | A successful answer lists the items Webex refused while it applied the others, such as dial patterns: `list` is the answer's list, `name` and `message` the fields of each item that name it and say why. `Send` returns a `*webexapi.RefusedError` with the answer when the list is not empty. | `Refused` |

## Facts that name other operations

A fact names an operation by its route, `"GET /organization/{orgid}/v2/team"`, in the fact's own spec, or with the spec file first for one in another spec: `"webex-cloud-calling.json GET /locations"`. Codegen gives the `*Operation` it is exported as, and stops when the route is not exported, or is not a GET where the fact names a read: a list, an item read, or a job's status or errors. Nothing acts on these facts: they tell a program what to send, and in what order.

| Fact | On | Meaning | `Operation` field |
|---|---|---|---|
| `x-webex-list-items: {"partial": "<item GET>"}` | list GET | The list's items lack fields that the item read gives. | `ListItems` |
| `x-webex-job: {"status", "errors", "id", "state", "done", "failed"}` | POST | The POST starts a job: `id` is the answer's field with its ID, `status` the read of its state and `errors` of what went wrong, each taking the ID as its path parameter, `state` the field to watch, and `done` and `failed` its final values. | `Job` |
| `x-webex-needs-first: {"op", "same", "when"}` | operation | `op` must succeed first. `same` maps where this operation names the object to where `op` does, each side `path:<name>`, `query:<name>` or `body:<path>`. `when`, if given, says in words which objects need it, such as "the location has Webex Calling"; the others don't. | `NeedsFirst` |

## Facts about bodies

Codegen reads these from the JSON body schema of each write, with the spec's own `required`, `readOnly` and `pattern`, into `Operation.BodyFacts`. A field's path is its names separated by `/`, with `[]` for each item of a list, such as `overrides[]/type`; the paths of a body that is itself a list start with `[]/`.

A fact an overlay set carries the evidence of the action that set it (`BodyFacts.RequiredEvidence`, `RequiredWhen.Evidence`, `FieldFacts.Evidence`): its probe's path, or its source. A fact without evidence is one only Cisco's spec states. `Operation.Check` reports how a body breaks the facts, each problem with that evidence; it sends nothing. The CLI refuses a write only for a problem with evidence, and `--skip-checks` sends it anyway, since many spec-only requirements are wrong. When a probe shows a spec requirement is false, record a fact that removes it.

| Fact | On | Meaning | Go |
|---|---|---|---|
| `required: [...]` | schema | The fields a write must hold, null included, as in JSON Schema; `nullable: false` says when null is refused. An update replaces the whole list, so a fact that adds a field repeats the spec's list with it. | `BodyFacts.Required` |
| `readOnly: true` | schema property | Reads return the field; a write must not send it. | `FieldFacts.ReadOnly` |
| `nullable: false` | schema property | A write must not send null; send the empty value or leave the field out. | `FieldFacts.NotNull` |
| `x-webex-clear: "either" \| "never" \| "null"` | schema property | How the value is removed: `either` null or `""` removes it; `never` means it cannot be removed, because Webex refuses both or answers success and keeps the value; `null` means null removes it and Webex refuses `""`. | `FieldFacts.Clear` |
| `x-webex-write-enum: [...]` | schema property | The values a write accepts, when fewer than the `enum` that reads return. | `FieldFacts.WriteEnum` |
| `pattern: "<regexp>"` | schema property | A regular expression (RE2, unanchored) a string value must match. | `FieldFacts.Pattern` |
| `x-webex-immutable: true` | schema property | An update must not change the value a create gave; `Check` compares it with the prior read. | `FieldFacts.Immutable` |
| `x-webex-required-when: {"<name>": {"field", "in", "required"}}` | operation | Fields a write needs when another field has one of the values in `in`; each rule is named, so each is its own action with its own evidence. A required field that is null, `""` or an empty list counts as missing. | `BodyFacts.RequiredWhen` |
| `x-webex-put: "keep-omitted"` | PUT operation | A field the body leaves out keeps its value. | `Operation.Put` |

These facts say how Webex treats a field, and no body breaks them, so `Check` reports none of them and they give a command no `--skip-checks`. The names follow Terraform's where it has one.

| Fact | On | Meaning | Go |
|---|---|---|---|
| `writeOnly: true` | schema property | A write takes the field and reads never return it, such as a password: Terraform's write-only argument. | `FieldFacts.WriteOnly` |
| `x-webex-computed: "always" \| "default"` | schema property | Webex sets the value. `always`: it ignores what a write sends, as Terraform's Computed, so a write may send back what a read gave, and the spec's `readOnly` is dropped. `default`: it fills the value when a write leaves the field out and keeps one that is sent, as Optional and Computed; the field must not be in `required`. | `FieldFacts.Computed` |
| `x-webex-ref: "<list route>"` | schema property | The value is the ID of an item the list returns. On a list of IDs, the fact goes on the list's property and holds for each ID in it. | `FieldFacts.Ref` |
| `x-webex-ref: {"by": "<field>", "lists": {"<value>": "<list route>"}}` | schema property | The value names an item of the list that the value of `by`, in the same object, chooses. | `FieldFacts.Ref` |
| `x-webex-read-as: "<path>"` | schema property | Reads give the value under another path, such as `location/id`. | `FieldFacts.ReadAs` |
| `x-webex-omitted: "clears" \| "keeps"` | schema property | What an update does with the field when its body leaves it out. Set per field: one PUT can do both. | `FieldFacts.Omitted` |
| `x-webex-whole: true` | schema property | An object sent in the field replaces the whole object, so a field it leaves out is removed. | `FieldFacts.Whole` |

`Operation.AnswerFacts` holds the references in each operation's JSON answer schema, by the answer's paths, since a program finds references in what it reads too.

## Other languages

`sdk/webexops/facts.json` holds every exported operation's method, host, path and facts, with their evidence, keyed by its Go name; a fact that names an operation gives its Go name. `make codegen` writes it from the operation table, and `go test ./sdk/webexops` fails when it is not current. A program in another language reads it at a release tag, from `https://raw.githubusercontent.com/Cloverhound/webex-cli/<tag>/sdk/webexops/facts.json`. Its `version` changes only when a key is renamed or removed, or changes meaning.

Add a value or a new key only with a fact that needs it, tested live.
