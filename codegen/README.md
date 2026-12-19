# Code generation

Run `make codegen` from the repository root to extract API specifications, generate Go commands, and refresh skill command references. Run `make refresh` to download collections first.

Generated files in the six command area packages must not be edited by hand. Change `generate_cli.py` for generation behavior or use `custom_*.go` with the generator skip lists for handwritten request implementations.

## OpenAPI specs

`download_specs.py` fetches Cisco's OpenAPI specs from `public-spec/` of github.com/webex/webex-openapi-specs into `openapi/`, all at one commit, which `openapi/SOURCE.json` records; `make download` takes the newest. `extract_api_spec.py` combines them with the collections route by route: Postman names and groups the commands, OpenAPI gives the descriptions and adds parameters, headers and body fields, and a route only OpenAPI has becomes a new command. Nothing a collection gives is removed, so existing flags stay. `compare_sources.py` reports where the two sources differ.

## Supplemental collections

APIs that Cisco has not published in Postman are described by hand in [`supplemental/`](supplemental/README.md). Each one joins the downloaded collection its `info.name` names and is regenerated with it, while `make download` leaves the folder alone. A route that a downloaded collection also documents is taken from the download.

## Naming overrides

Define route-specific group names, command names, and compatibility aliases in `naming_overrides.py`. Overrides are keyed by collection, source group, HTTP method, and route so collection reordering does not affect names. Use meaningful resource/action names rather than numeric collision suffixes. IDs belong in flags; exact `get-id`, `delete-id`, `patch-id`, and `update-id` names are shortened centrally with compatibility aliases and collision checks.

Preserve aliases when a name changes without changing the operation. Do not reuse an alias for a different operation or request format. Keep legacy FDL import/export distinct from current typed flow documents. Duplicate route exclusions must identify a replacement; extraction fails if that replacement disappears.

## API facts

[`overlays/`](overlays/README.md) holds API behaviour that neither source describes or that one gets wrong, such as a route that takes the organization only in its body, a content type, or a note for `--help`. Each file is an OpenAPI Overlay for one spec, and each fact carries the evidence it was found on. `extract_api_spec.py` applies them to the specs before combining them with the collections; a route only Postman has gets an empty operation first, so facts can name it. A fact whose route is gone, or that has no evidence, stops codegen.

After changes, run `make codegen`, `make check`, and `python3 -m unittest discover -s codegen -p 'test_*.py'`. Update the [command migration reference](../docs/command-migration.md), [command inventory](../docs/command-inventory.md), and affected documentation/skills when public commands change.
