# Webex API facts: design note

Status: design only. Nothing here is implemented yet.

Cisco's Postman collections and OpenAPI specs describe routes, parameters and
example bodies. They leave out behaviour that every program calling Webex has to
know: where a field really goes, what a PUT does to fields it does not send, how
to clear a value. Today that knowledge is spread across `codegen/operation_notes.py`,
`codegen/paging_overrides.json`, handwritten commands and other programs.

The plan is to record each such fact once, against the route it is about, as an
`x-webex-*` extension in an OpenAPI Overlay document (`spec/overlays/`), and to
compile the facts into each `*Operation` in `sdk/webexops`. A program then reads
the fact from the operation instead of knowing it.

## Vocabulary

| Extension | Value | Meaning |
|---|---|---|
| `x-webex-org-in-body` | field name | The organization goes in this body field. A query `orgId` alone is ignored or refused. |
| `x-webex-put` | `replace`, `merge` or `keep-omitted` | What a PUT does to fields it does not send: removes or resets them, merges the body into the object, or leaves them as they are. |
| `x-webex-clear` | `null` | How to clear a field: send it as JSON null. Leaving it out does not clear it. |
| `x-webex-read-name` / `x-webex-write-name` | field name | The same value has a different field name in reads and in writes. |
| `x-webex-id-fallback` | field name | The field that identifies the object when the usual ID field is missing from a response. |
| `x-webex-item-read` | `via-list` | The object cannot be read by ID; read it from the list. |
| `x-webex-echo` | `true` or `false` | Whether a write returns the object as stored. |
| `x-webex-job` | job route | The write starts an asynchronous job; follow it at this route. |
| `x-webex-errors` | list of status, code and meaning | Errors the route returns that the spec does not document, and what each means. |
| `x-webex-evidence` | `{kind, date, org, probe}` | How the fact was established. |

## Evidence

Every fact carries `x-webex-evidence`:

- `kind`: `doc` (Cisco documentation, with a link), `probe` (a live check), or
  `observed` (seen in real use and not yet probed);
- `date`: when it was last confirmed;
- `org`: which kind of organization it was confirmed on, described, never named;
- `probe`: for `kind: probe`, the name of the live check that confirms it.

A probe writes only to objects it created, named with the prefix `zz-probe-`, and
removes them afterwards.

## Where facts go

- A fact about one route goes in an overlay and becomes a field of its `*Operation`.
- A fact that joins several routes, such as reading one object from two APIs,
  belongs in the `config` module, not in the overlay.
- Until overlays exist, keep adding notes to `codegen/operation_notes.py`; they
  will move into overlays.
