#!/bin/sh
# What the two location PUTs do with the fields they leave out, "" and null.
#
# PUT /locations/{id}: needs name, and an address needs country; leaving out
# preferredLanguage clears it, while timeZone and address are kept; an address is
# replaced whole, so leaving out address2 clears it; address2, city, state and
# postalCode take "" (read back as "") and null (removed), but once the location
# has Webex Calling, city, state and postalCode refuse both with 400.
#
# PUT /telephony/config/locations/{id}: keeps the fields it leaves out;
# externalCallerIdName refuses "" and keeps its value for null; outsideDialDigit
# refuses "" and is cleared by null; callingLineId.name keeps its value for both.
#
# Creates a zz-probe location, enables Webex Calling on it, and on exit disables
# calling and deletes the location.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/calling-location-put.sh
set -eu
. "$(dirname "$0")/common.sh"

base='{"name":"zz-probe-loc","address":{"address1":"170 W Tasman Dr","address2":"Suite 1","city":"San Jose","state":"CA","postalCode":"95134","country":"US"}}'
create=$(printf '%s' "$base" | jq -c '. + {timeZone:"America/Los_Angeles", preferredLanguage:"fr_fr", announcementLanguage:"en_us"}')
loc=$(wx calling locations create --body "$create" | jq -r '.id // empty')
[ -n "$loc" ] || fail "the location was not created"
calling=no
cleanup() {
  if [ $calling = yes ]; then
    job=$(wx calling location-call disable-webex-calling --location-id "$loc" --location-name zz-probe-loc --force-delete 2>/dev/null | jq -r '.id // empty')
    i=0; status=
    while [ -n "$job" ] && [ $i -lt 30 ]; do
      status=$(wx calling location-call get-disable-calling-job-status --job-id "$job" | jq -r '.latestExecutionStatus // empty')
      case $status in COMPLETED|FAILED|STOPPED|ABANDONED) break ;; esac
      sleep 10; i=$((i + 1))
    done
    [ "$status" = COMPLETED ] || echo "FAIL: disabling calling on location $loc ended ${status:-without a job}"
  fi
  wx calling locations delete --location-id "$loc" >/dev/null 2>&1 || echo "FAIL: could not delete location $loc"
}
trap cleanup EXIT

expect() { # label, actual, expected
  [ "$2" = "$3" ] || fail "$1: got $2, want $3"
  echo "ok: $1"
}
put() { wxs calling locations update --location-id "$loc" --body "$1" 2>&1; }
edit() { printf '%s' "$base" | jq -c "$1"; }
reset() { put "$base" >/dev/null; }
field() { wx calling locations get --location-id "$loc" | jq -c ".$1"; }
refused() { # label, body, text the 400 answer must contain
  status=0; out=$(put "$2") || status=$?
  case $status:$out in
    0:*) fail "$1 was accepted" ;;
    *"API error 400:"*"$3"*) echo "ok: $1 is refused" ;;
    *) fail "$1: $out" ;;
  esac
}

refused "a PUT without name" "$(edit 'del(.name)')" "location name cannot be null or empty"
refused "an address without country" "$(edit 'del(.address.country)')" "Country code should not be Null"

address() { wx calling locations get --location-id "$loc" | jq -cS .address; }
sent() { edit "$1 | .address" | jq -cS .; } # the address a body built by edit sends

expect "the create set preferredLanguage" "$(field preferredLanguage)" '"fr_fr"'
expect "the create set the whole address" "$(address)" "$(sent .)"
put '{"name":"zz-probe-loc"}' >/dev/null
expect "leaving out preferredLanguage clears it" "$(field preferredLanguage)" null
expect "leaving out timeZone keeps it" "$(field timeZone)" '"America/Los_Angeles"'
expect "leaving out address keeps all of it" "$(address)" "$(sent .)"
put "$(edit 'del(.address.address2)')" >/dev/null
expect "an address without address2 replaces the address" "$(address)" "$(sent 'del(.address.address2)')"
reset; put "$(edit 'del(.address.postalCode)')" >/dev/null
expect "an address without postalCode replaces the address" "$(address)" "$(sent 'del(.address.postalCode)')"
for f in address2 city state postalCode; do
  reset; put "$(edit ".address.$f = \"\"")" >/dev/null
  expect "$f \"\" reads back as \"\"" "$(field "address.$f")" '""'
  reset; put "$(edit ".address.$f = null")" >/dev/null
  expect "$f null removes it" "$(field "address | has(\"$f\")")" false
done
reset

wx calling location-call enable-webex-calling --body "$(printf '%s' "$create" | jq -c --arg id "$loc" '. + {id: $id}')" >/dev/null
calling=yes
put "$(edit '.address.address2 = ""')" >/dev/null
expect 'with calling, address2 "" reads back as ""' "$(field address.address2)" '""'
reset; put "$(edit '.address.address2 = null')" >/dev/null
expect "with calling, address2 null removes it" "$(field 'address | has("address2")')" false
reset
for f in city state postalCode; do
  refused "$f \"\" on a calling location" "$(edit ".address.$f = \"\"")" "PUT failed"
  refused "$f null on a calling location" "$(edit ".address.$f = null")" "PUT failed"
done

tput() { wxs calling location-call update-webex-calling --location-id "$loc" --body "$1" 2>&1; }
tfield() { wx calling location-call get-webex-calling --location-id "$loc" | jq -c ".$1"; }
trefused() { # label, body
  status=0; out=$(tput "$2") || status=$?
  case $status:$out in
    0:*) fail "$1 was accepted" ;;
    *"API error 400:"*"Validation failure"*) echo "ok: $1 is refused" ;;
    *) fail "$1: $out" ;;
  esac
}
set_all='{"externalCallerIdName":"zzprobe Ext","outsideDialDigit":"9","callingLineId":{"name":"zzprobe CLID"}}'
tput "$set_all" >/dev/null
expect "the telephony PUT set outsideDialDigit" "$(tfield outsideDialDigit)" '"9"'
tput '{"externalCallerIdName":"zzprobe Ext2"}' >/dev/null
expect "a telephony PUT of one field changes it" "$(tfield externalCallerIdName)" '"zzprobe Ext2"'
expect "and keeps outsideDialDigit, which it leaves out" "$(tfield outsideDialDigit)" '"9"'
expect "and keeps callingLineId.name, which it leaves out" "$(tfield callingLineId.name)" '"zzprobe CLID"'
trefused 'externalCallerIdName ""' '{"externalCallerIdName":""}'
tput '{"externalCallerIdName":null}' >/dev/null
expect "externalCallerIdName null keeps it" "$(tfield externalCallerIdName)" '"zzprobe Ext2"'
trefused 'outsideDialDigit ""' '{"outsideDialDigit":""}'
expect 'outsideDialDigit "" left it' "$(tfield outsideDialDigit)" '"9"'
tput '{"outsideDialDigit":null}' >/dev/null
expect "outsideDialDigit null clears it" "$(tfield outsideDialDigit)" null
tput '{"callingLineId":{"name":""}}' >/dev/null
expect 'callingLineId.name "" keeps it' "$(tfield callingLineId.name)" '"zzprobe CLID"'
tput '{"callingLineId":{"name":null}}' >/dev/null
expect "callingLineId.name null keeps it" "$(tfield callingLineId.name)" '"zzprobe CLID"'
