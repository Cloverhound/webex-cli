#!/bin/sh
# The Contact Center journey person PATCH routes take application/json-patch+json.
# Creates a zz-probe person in the given journey workspace, changes it through
# each route with the CLI's request, and deletes it on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/journey-person-patch.sh <workspace ID>
set -eu
. "$(dirname "$0")/common.sh"
ws=${1:?give a journey workspace ID}

person=$(wx cc journey create-person --workspace-id "$ws" \
  --first-name zzprobe --last-name Probe --email zz-probe@example.com | jq -r '.data.id // empty')
[ -n "$person" ] || fail "the person was not created"
trap 'wx cc journey delete-person-id --workspace-id "$ws" --person-id "$person" >/dev/null 2>&1 || echo "FAIL: could not delete person $person"' EXIT

wx cc journey create-one-more-identities-person --workspace-id "$ws" \
  --person-id "$person" --temporary-id zz-probe-t1 >/dev/null
echo "ok: PATCH /admin/v1/api/person/add-identities/..."

wx cc journey create-remove-replace-person --workspace-id "$ws" \
  --person-id "$person" --body '[{"op":"replace","path":"/lastName","value":"Probed"}]' >/dev/null
echo "ok: PATCH /admin/v1/api/person/workspace-id/.../person-id/..."

wx cc journey-customer-identification delete-one-more-identities-person \
  --workspace-id "$ws" --person-id "$person" --body '["zz-probe-t1"]' >/dev/null
echo "ok: PATCH /admin/v1/api/person/remove-identities/..."
