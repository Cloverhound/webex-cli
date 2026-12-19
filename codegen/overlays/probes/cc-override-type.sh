#!/bin/sh
# Each entry of a Contact Center override set needs type WORKING_HOURS or
# NON_WORKING_HOURS on a write: UNSELECTED, which reads can return, and a
# missing type are refused. A set that is created is deleted at once.
#
# Usage: WEBEX_PROBE_USER=<admin email> probes/cc-override-type.sh
# WEBEX names the CLI binary to test (default: webex).
set -u
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}

attempt() { # label, extra entry fields, expected: refused or created
  body='{"name":"zz-probe-overrides","timezone":"America/New_York","overrides":[{"name":"zzprobe","startDateTime":"2027-01-05T00:00","endDateTime":"2027-01-05T23:59","workingHours":true'$2'}]}'
  if out=$("$webex" cc overrides create --user "$user" --body "$body" 2>&1); then
    "$webex" cc overrides delete --user "$user" --id "$(echo "$out" | jq -r .id)" >/dev/null 2>&1
    [ "$3" = created ] && echo "ok: $1 created" || { echo "FAIL: $1 created"; exit 1; }
  else
    case $out in
      *"type should be WORKING_HOURS or NON_WORKING_HOURS"*) [ "$3" = refused ] && echo "ok: $1 refused" || { echo "FAIL: $1: $out"; exit 1; } ;;
      *) echo "FAIL: $1: $out"; exit 1 ;;
    esac
  fi
}
attempt 'type UNSELECTED' ',"type":"UNSELECTED"' refused
attempt 'no type' '' refused
attempt 'type WORKING_HOURS' ',"type":"WORKING_HOURS"' created
