#!/bin/sh
# Facts about a Webex Calling location and the objects in it:
#
# - A trunk's locationId names a location: one that names none answers 404
#   "Group not found". A trunk read gives it as location.id, with no locationId,
#   and never returns password.
# - A dial plan's routeId names a trunk when routeType is TRUNK, and a route group
#   when it is ROUTE_GROUP: an ID of the other kind answers 404.
# - A dial pattern change applies the patterns Webex takes and answers 206 with
#   the ones it refuses in dialPatternStatus.
# - The hunt group and call queue lists leave out agents and callPolicies, which
#   the item reads give. A voicemail group read never returns passcode.
# - A location with Calling can't be deleted: 409 "Location is being referenced".
#   The disable-Calling job ends FAILED while a dial plan routes to the location's
#   trunk, its errors saying "Trunk(s) in use in the location", and leaves the
#   trunk. With no such dial plan it runs to COMPLETED, removes the location's
#   trunk, hunt group, call queue and voicemail group, and then the delete is
#   accepted. A location that never had Calling is deleted at once.
#
# Creates a zz-probe location with Webex Calling and the objects above, and on
# exit deletes what is left.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/calling-location-objects.sh
set -eu
. "$(dirname "$0")/common.sh"

name=zz-probe-loc-objects
create='{"name":"'$name'","timeZone":"America/Los_Angeles","preferredLanguage":"en_us","announcementLanguage":"en_us","address":{"address1":"170 W Tasman Dr","city":"San Jose","state":"CA","postalCode":"95134","country":"US"}}'
loc=$(wx calling locations create --body "$create" | jq -r '.id // empty')
[ -n "$loc" ] || fail "the location was not created"
calling=no trunk= group= plans= hg= cq= vm=
disable() { # prints the job's final status and its ID
  job=$(wx calling location-call disable-webex-calling --location-id "$loc" --location-name "$name" --force-delete | jq -r '.id // empty')
  i=0 status=
  while [ -n "$job" ] && [ $i -lt 30 ]; do
    status=$(wx calling location-call get-disable-calling-job-status --job-id "$job" | jq -r '.latestExecutionStatus // empty')
    case $status in COMPLETED|FAILED) break ;; esac
    sleep 10; i=$((i + 1))
  done
  echo "${status:-no-job} $job"
}
cleanup() {
  for p in $plans; do
    wx calling call-routing delete-dial-plan --dial-plan-id "$p" >/dev/null 2>&1 || echo "FAIL: could not delete dial plan $p"
  done
  [ -z "$group" ] || wx calling call-routing delete-route-group-org --route-group-id "$group" >/dev/null 2>&1 || echo "FAIL: could not delete route group $group"
  if [ $calling = yes ]; then
    status=$(disable 2>&1) || true
    [ "${status%% *}" = COMPLETED ] || echo "FAIL: disabling Calling on location $loc ended $status"
  fi
  [ -z "$loc" ] || wx calling locations delete --location-id "$loc" >/dev/null 2>&1 || echo "FAIL: could not delete location $loc"
}
trap cleanup EXIT

expect() { # label, actual, expected
  [ "$2" = "$3" ] || fail "$1: got $2, want $3"
  echo "ok: $1"
}
refused() { # label, status, text the answer must contain; reads $out
  case $out in
    *"API error $2:"*"$3"*) echo "ok: $1 is refused" ;;
    *) fail "$1: $out" ;;
  esac
}

wx calling location-call enable-webex-calling --body "$(printf '%s' "$create" | jq -c --arg id "$loc" '. + {id: $id}')" >/dev/null
calling=yes

trunk_body() { jq -cn --arg l "$1" --arg n "$2" '{name: $n, locationId: $l, password: "zzProbe-Passw0rd1",
  trunkType: "REGISTERING", deviceType: "Cisco CUBE Local Gateway", maxConcurrentCalls: 250}'; }
nowhere=Y2lzY29zcGFyazovL3VzL0xPQ0FUSU9OLzAwMDAwMDAwLTAwMDAtMDAwMC0wMDAwLTAwMDAwMDAwMDAwMA
out=$(wx calling call-routing create-trunk --body "$(trunk_body "$nowhere" zz-probe-trunk-nowhere)" 2>&1) && {
  wx calling call-routing delete-trunk --trunk-id "$(printf '%s' "$out" | jq -r .id)" >/dev/null 2>&1 || true
  fail "a trunk whose locationId names no location was created"
}
refused "a trunk whose locationId names no location" 404 "Group not found"

trunk=$(wx calling call-routing create-trunk --body "$(trunk_body "$loc" zz-probe-trunk)" | jq -r '.id // empty')
[ -n "$trunk" ] || fail "the trunk was not created"
read=$(wx calling call-routing get-trunk --trunk-id "$trunk")
expect "a trunk read gives locationId as location.id" "$(printf '%s' "$read" | jq -r .location.id)" "$loc"
expect "a trunk read has no locationId" "$(printf '%s' "$read" | jq 'has("locationId")')" false
expect "a trunk read has no password" "$(printf '%s' "$read" | jq 'has("password")')" false

group=$(wx calling call-routing create-route-group --body "$(jq -cn --arg t "$trunk" \
  '{name: "zz-probe-rg", localGateways: [{id: $t, priority: 1}]}')" | jq -r '.id // empty')
[ -n "$group" ] || fail "the route group was not created"

plan() { # name, routeType, routeId, patterns as JSON
  wx calling call-routing create-dial-plan --body "$(jq -cn --arg n "$1" --arg t "$2" --arg r "$3" --argjson p "$4" \
    '{name: $n, routeType: $t, routeId: $r, dialPatterns: $p}')" 2>&1
}
for kind in "TRUNK $group" "ROUTE_GROUP $trunk"; do
  set -- $kind
  out=$(plan zz-probe-dp-wrong "$1" "$2" '[]') && {
    plans="$plans $(printf '%s' "$out" | jq -r .id)"
    fail "a $1 dial plan naming the other kind of route was created"
  }
  refused "a $1 dial plan naming the other kind of route" 404 "not found"
done
p=$(plan zz-probe-dp-trunk TRUNK "$trunk" '["+19995550100"]' | jq -r '.id // empty')
[ -n "$p" ] || fail "a TRUNK dial plan naming the trunk was refused"
plans="$plans $p"
echo "ok: a TRUNK dial plan naming the trunk is accepted"
g=$(plan zz-probe-dp-group ROUTE_GROUP "$group" '[]' | jq -r '.id // empty')
[ -n "$g" ] || fail "a ROUTE_GROUP dial plan naming the route group was refused"
plans="$plans $g"
echo "ok: a ROUTE_GROUP dial plan naming the route group is accepted"

# The CLI reports the refusals the answer lists as an error naming each.
status=0
out=$(wx calling call-routing update-dial-patterns --dial-plan-id "$p" \
  --body '{"dialPatterns":[{"dialPattern":"+19995550101","action":"ADD"},{"dialPattern":"+1abc","action":"ADD"}]}' 2>&1) || status=$?
case $status:$out in
  0:*) fail "a change with an invalid pattern was reported as a success: $out" ;;
  *"answered 206 but refused 1 of the items"*"+1abc ([Error 27334] Invalid format for premises dial pattern"*)
    echo "ok: a change with an invalid pattern answers 206 listing only that pattern" ;;
  *) fail "the pattern change: $out" ;;
esac
expect "the pattern Webex took is added" "$(wx calling location-call list-dial-patterns --dial-plan-id "$p" | jq -c '.dialPatterns | sort')" \
  '["+19995550100","+19995550101"]'

hg=$(wx calling hunt-group create --location-id "$loc" --body '{"name":"zz-probe-hg","extension":"7101","agents":[],
  "callPolicies":{"policy":"CIRCULAR","waitingEnabled":false,"groupBusyEnabled":false,
  "noAnswer":{"nextAgentEnabled":false,"nextAgentRings":5,"forwardEnabled":false,"destinationVoicemailEnabled":false},
  "busyRedirect":{"enabled":false},"businessContinuityRedirect":{"enabled":false}}}' | jq -r '.id // empty')
[ -n "$hg" ] || fail "the hunt group was not created"
cq=$(wx calling call-queue create-customer-assist --location-id "$loc" --body '{"name":"zz-probe-cq","extension":"7102","agents":[],
  "callPolicies":{"policy":"CIRCULAR","callBounce":{"callBounceEnabled":false},"distinctiveRing":{"enabled":false}},
  "queueSettings":{"queueSize":10}}' | jq -r '.id // empty')
[ -n "$cq" ] || fail "the call queue was not created"
partial() { # label, list item, item read
  [ -n "$2" ] || fail "the $1 is not in its list"
  expect "the $1 list item has no agents or callPolicies" "$(printf '%s' "$2" | jq -c '[has("agents"), has("callPolicies")]')" '[false,false]'
  expect "the $1 read has agents and callPolicies" "$(printf '%s' "$3" | jq -c '[has("agents"), has("callPolicies")]')" '[true,true]'
}
partial "hunt group" "$(wx calling hunt-group list --location-id "$loc" | jq -c --arg id "$hg" '.huntGroups[] | select(.id == $id)')" \
  "$(wx calling hunt-group get --location-id "$loc" --hunt-group-id "$hg")"
partial "call queue" "$(wx calling call-queue list-customer-assist --location-id "$loc" | jq -c --arg id "$cq" '.queues[] | select(.id == $id)')" \
  "$(wx calling call-queue get-customer-assist --location-id "$loc" --queue-id "$cq")"

vm=$(wx calling location-voicemail create-group --location-id "$loc" --body '{"name":"zz-probe-vm","extension":"7103",
  "passcode":"739182","languageCode":"en_us","messageStorage":{"storageType":"INTERNAL"},"notifications":{"enabled":false},
  "faxMessage":{"enabled":false},"transferToNumber":{"enabled":false},"emailCopyOfMessage":{"enabled":false}}' | jq -r '.id // empty')
[ -n "$vm" ] || fail "the voicemail group was not created"
expect "a voicemail group read has no passcode" \
  "$(wx calling location-voicemail get-group --location-id "$loc" --voicemail-group-id "$vm" | jq 'has("passcode")')" false

out=$(wx calling locations delete --location-id "$loc" 2>&1) && { loc=; fail "the location was deleted with Calling on"; }
refused "deleting a location with Calling" 409 "Location is being referenced"

wx calling call-routing delete-dial-plan --dial-plan-id "$g" >/dev/null
plans=$p
wx calling call-routing delete-route-group-org --route-group-id "$group" >/dev/null
group=
set -- $(disable)
expect "the disable-Calling job while a dial plan routes to the trunk" "$1" FAILED
errors=$(wx calling location-call get-errors-disable-calling-job --job-id "$2" | jq -r '[.items[].error.message[].description] | join("; ")')
case $errors in
  *"Trunk(s) in use in the location"*) echo "ok: its errors say the trunk is in use" ;;
  *) fail "the failed job's errors: $errors" ;;
esac
wx calling call-routing get-trunk --trunk-id "$trunk" >/dev/null || fail "the failed job removed the trunk"
echo "ok: the failed job leaves the trunk"

wx calling call-routing delete-dial-plan --dial-plan-id "$p" >/dev/null
plans=
set -- $(disable)
expect "the disable-Calling job" "$1" COMPLETED
calling=no
gone() { # label, command...
  label=$1; shift
  out=$(wx "$@" 2>&1) && fail "$label is still there: $out"
  refused "$label after the job" 404 ""
}
gone "a read of the trunk" calling call-routing get-trunk --trunk-id "$trunk"
gone "a read of the hunt group" calling hunt-group get --location-id "$loc" --hunt-group-id "$hg"
gone "a read of the call queue" calling call-queue get-customer-assist --location-id "$loc" --queue-id "$cq"
gone "a read of the voicemail group" calling location-voicemail get-group --location-id "$loc" --voicemail-group-id "$vm"
unfinished=$(wx calling location-call list-disable-calling-jobs --paginate |
  jq -c '[.[].latestExecutionStatus | select(. != "COMPLETED" and . != "FAILED")]')
expect "every earlier job ended COMPLETED or FAILED" "$unfinished" '[]'

wx calling locations delete --location-id "$loc" >/dev/null || fail "the location delete after the job was refused"
loc=
echo "ok: the location delete after the job is accepted"

loc=$(wx calling locations create --body "$(printf '%s' "$create" | jq -c '.name = "zz-probe-loc-plain"')" | jq -r '.id // empty')
[ -n "$loc" ] || fail "the location without Calling was not created"
wx calling locations delete --location-id "$loc" >/dev/null || fail "the delete of a location that never had Calling was refused"
loc=
echo "ok: a location that never had Calling is deleted at once"
