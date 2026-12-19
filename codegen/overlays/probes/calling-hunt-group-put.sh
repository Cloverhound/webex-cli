#!/bin/sh
# What a Calling hunt group PUT does with the fields it leaves out, "" and null:
# omitted fields keep their values; dialByName is cleared by "" or null;
# firstName and lastName answer 204 to "" and null but keep their values; name
# refuses "" with 400. Creates a zz-probe hunt group and deletes it on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> probes/calling-hunt-group-put.sh <location ID> <free extension>
# WEBEX names the CLI binary to test (default: webex).
set -eu
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}
loc=${1:?give a location ID}
ext=${2:?give an extension no one in the location has}

hg=$("$webex" calling hunt-group create --user "$user" --location-id "$loc" --body '{"name":"zz-probe-hg","extension":"'"$ext"'",
  "firstName":"zzprobe","lastName":"Hunt","enabled":true,"agents":[],"callPolicies":{"policy":"CIRCULAR","waitingEnabled":false,
  "noAnswer":{"nextAgentEnabled":false,"nextAgentRings":5,"forwardEnabled":false,"numberOfRings":15,"destinationVoicemailEnabled":false}}}' | jq -r .id)
trap '"$webex" calling hunt-group delete --user "$user" --location-id "$loc" --hunt-group-id "$hg" >/dev/null 2>&1' EXIT

put() { "$webex" calling hunt-group update --user "$user" --location-id "$loc" --hunt-group-id "$hg" --body "$1" >/dev/null 2>&1; }
field() { "$webex" calling hunt-group get --user "$user" --location-id "$loc" --hunt-group-id "$hg" | jq -r ".$1 // \"(none)\""; }
expect() { # label, actual, expected
  [ "$2" = "$3" ] && echo "ok: $1" || { echo "FAIL: $1: got $2, want $3"; exit 1; }
}

put '{"dialByName":"zzprobe Dial"}'
expect "a PUT keeps the fields it leaves out" "$(field firstName)" zzprobe
put '{"dialByName":""}'
expect 'dialByName "" clears it' "$(field dialByName)" '(none)'
put '{"dialByName":"zzprobe Dial"}'; put '{"dialByName":null}'
expect 'dialByName null clears it' "$(field dialByName)" '(none)'
put '{"lastName":""}'
expect 'lastName "" is ignored' "$(field lastName)" Hunt
put '{"lastName":null}'
expect 'lastName null is ignored' "$(field lastName)" Hunt
put '{"firstName":""}'; put '{"firstName":null}'
expect 'firstName "" and null are ignored' "$(field firstName)" zzprobe
if put '{"name":""}'; then echo 'FAIL: name "" was accepted'; exit 1; fi
echo 'ok: name "" is refused'
