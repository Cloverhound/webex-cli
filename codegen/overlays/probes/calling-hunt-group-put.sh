#!/bin/sh
# What a Calling hunt group PUT does with the fields it leaves out, "" and null:
# omitted fields keep their values; dialByName is cleared by "" or null;
# firstName and lastName answer 204 to "" and null but keep their values; name
# refuses "" with 400 and keeps its value for null; extension is cleared by ""
# or null. Creates a zz-probe hunt group and deletes it on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/calling-hunt-group-put.sh <location ID> <free extension>
set -eu
. "$(dirname "$0")/common.sh"
loc=${1:?give a location ID}
ext=${2:?give an extension no one in the location has}

hg=$(wx calling hunt-group create --location-id "$loc" --body '{"name":"zz-probe-hg","extension":"'"$ext"'",
  "firstName":"zzprobe","lastName":"Hunt","enabled":true,"agents":[],"callPolicies":{"policy":"CIRCULAR","waitingEnabled":false,
  "noAnswer":{"nextAgentEnabled":false,"nextAgentRings":5,"forwardEnabled":false,"numberOfRings":15,"destinationVoicemailEnabled":false}}}' \
  | jq -r '.id // empty')
[ -n "$hg" ] || fail "the hunt group was not created"
trap 'wx calling hunt-group delete --location-id "$loc" --hunt-group-id "$hg" >/dev/null 2>&1 || echo "FAIL: could not delete hunt group $hg"' EXIT

put() { wxs calling hunt-group update --location-id "$loc" --hunt-group-id "$hg" --body "$1" 2>&1; }
field() { wx calling hunt-group get --location-id "$loc" --hunt-group-id "$hg" | jq -r ".$1 // \"(none)\""; }
expect() { # label, actual, expected
  [ "$2" = "$3" ] || fail "$1: got $2, want $3"
  echo "ok: $1"
}

put '{"dialByName":"zzprobe Dial"}' >/dev/null
expect "dialByName is set" "$(field dialByName)" 'zzprobe Dial'
expect "a PUT keeps the fields it leaves out" "$(field firstName)" zzprobe
put '{"dialByName":""}' >/dev/null
expect 'dialByName "" clears it' "$(field dialByName)" '(none)'
put '{"dialByName":"zzprobe Dial"}' >/dev/null
expect "dialByName is set again" "$(field dialByName)" 'zzprobe Dial'
put '{"dialByName":null}' >/dev/null
expect 'dialByName null clears it' "$(field dialByName)" '(none)'
put '{"lastName":""}' >/dev/null
expect 'lastName "" is ignored' "$(field lastName)" Hunt
put '{"lastName":null}' >/dev/null
expect 'lastName null is ignored' "$(field lastName)" Hunt
put '{"firstName":""}' >/dev/null; put '{"firstName":null}' >/dev/null
expect 'firstName "" and null are ignored' "$(field firstName)" zzprobe

status=0; out=$(put '{"name":""}') || status=$?
case $status:$out in
  0:*) fail 'name "" was accepted' ;;
  *"less than minLength facet (1)"*) echo 'ok: name "" is refused' ;;
  *) fail "name \"\": $out" ;;
esac
status=0; out=$(put '{"name":null}') || status=$?
expect "name null leaves the name (status $status)" "$(field name)" zz-probe-hg

put '{"extension":""}' >/dev/null
expect 'extension "" clears it' "$(field extension)" '(none)'
put '{"extension":"'"$ext"'"}' >/dev/null
expect "extension is set again" "$(field extension)" "$ext"
put '{"extension":null}' >/dev/null
expect 'extension null clears it' "$(field extension)" '(none)'
