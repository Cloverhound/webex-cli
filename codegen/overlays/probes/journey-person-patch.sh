#!/bin/sh
# The Contact Center journey person PATCH routes take application/json-patch+json.
# Creates a zz-probe person in the given journey workspace, changes it through
# each route with the CLI's request, and deletes it on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> probes/journey-person-patch.sh <workspace ID>
# WEBEX names the CLI binary to test (default: webex).
set -eu
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}
ws=${1:?give a journey workspace ID}

person=$("$webex" cc journey create-person --user "$user" --workspace-id "$ws" \
  --first-name zzprobe --last-name Probe --email zz-probe@example.com | jq -r .data.id)
trap '"$webex" cc journey delete-person-id --user "$user" --workspace-id "$ws" --person-id "$person" >/dev/null 2>&1' EXIT

"$webex" cc journey create-one-more-identities-person --user "$user" --workspace-id "$ws" \
  --person-id "$person" --temporary-id zz-probe-t1 >/dev/null
echo "ok: PATCH /admin/v1/api/person/add-identities/..."

"$webex" cc journey create-remove-replace-person --user "$user" --workspace-id "$ws" \
  --person-id "$person" --body '[{"op":"replace","path":"/lastName","value":"Probed"}]' >/dev/null
echo "ok: PATCH /admin/v1/api/person/workspace-id/.../person-id/..."

"$webex" cc journey-customer-identification delete-one-more-identities-person --user "$user" \
  --workspace-id "$ws" --person-id "$person" --body '["zz-probe-t1"]' >/dev/null
echo "ok: PATCH /admin/v1/api/person/remove-identities/..."
