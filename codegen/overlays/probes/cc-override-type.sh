#!/bin/sh
# Each entry of a Contact Center override set needs type WORKING_HOURS or
# NON_WORKING_HOURS on a write: UNSELECTED, which reads can return, and a
# missing type are refused. A set that is created is deleted at once.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-override-type.sh
set -eu
. "$(dirname "$0")/common.sh"

attempt() { # label, extra entry fields, expected: refused or created
  body='{"name":"zz-probe-overrides","timezone":"America/New_York","overrides":[{"name":"zzprobe","startDateTime":"2027-01-05T00:00","endDateTime":"2027-01-05T23:59","workingHours":true'$2'}]}'
  status=0; out=$(wxs cc overrides create --body "$body" 2>&1) || status=$?
  if [ "$status" -eq 0 ]; then
    id=$(echo "$out" | jq -r '.id // empty')
    wx cc overrides delete --id "$id" >/dev/null 2>&1 || fail "could not delete override set $id"
    [ "$3" = created ] || fail "$1 was accepted"
    echo "ok: $1 created"
    return
  fi
  case $out in
    *"type should be WORKING_HOURS or NON_WORKING_HOURS"*) [ "$3" = refused ] || fail "$1: $out"; echo "ok: $1 refused" ;;
    *) fail "$1: $out" ;;
  esac
}
attempt 'type UNSELECTED' ',"type":"UNSELECTED"' refused
attempt 'no type' '' refused
attempt 'type WORKING_HOURS' ',"type":"WORKING_HOURS"' created
