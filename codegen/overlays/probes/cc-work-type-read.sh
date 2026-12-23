#!/bin/sh
# A Contact Center work type read by ID needs Accept to name application/hal+json:
# with application/json alone, Webex answers 406 "Not Acceptable". The CLI sends
# the Accept the fact gives, so its get returns the work type.
#
# Creates a zz-probe work type and deletes it on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-work-type-read.sh
set -eu
. "$(dirname "$0")/common.sh"

id=$(wx cc work-types create --body '{"name":"zz-probe-work-type","active":true,"workTypeCode":"IDLE_CODE"}' | jq -r '.id // empty')
[ -n "$id" ] || fail "the work type was not created"
trap 'wx cc work-types delete --id "$id" >/dev/null 2>&1 || echo "FAIL: could not delete work type $id"' EXIT

sent=$(wx cc work-types get --id "$id" --debug 2>&1 >/dev/null | grep -i '^DEBUG: *accept:' || true)
case $sent in
  *application/hal+json*) echo "ok: the get sends $sent" ;;
  *) fail "the get sent ${sent:-no Accept}" ;;
esac
got=$(wx cc work-types get --id "$id" | jq -r '.id // empty') || fail "the get failed"
[ "$got" = "$id" ] || fail "the get returned $got"
echo "ok: the get returns the work type"
