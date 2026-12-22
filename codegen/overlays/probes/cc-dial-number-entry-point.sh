#!/bin/sh
# A Contact Center dial number mapping needs entryPointId, on create and on a
# full update, but not entryPointName, which the spec also lists as required and
# a read by ID leaves out. Creates a zz-probe telephony entry point mapped to a free
# extension, and deletes both on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/cc-dial-number-entry-point.sh <location ID> <telephony region ID> <extension>
# where the location is a Webex Calling location and no one has the extension;
# Webex Calling shows it as taken until the mapping is deleted.
set -eu
. "$(dirname "$0")/common.sh"
loc=${1:?give a Webex Calling location ID}
region=${2:?give a telephony region ID}
ext=${3:?give an extension no one has}

taken=$(wx calling numbers get-phone-org --extension "$ext" | jq -e '.phoneNumbers | length') || fail "could not look up extension $ext"
[ "$taken" = 0 ] || fail "extension $ext is taken"

ep=$(wx cc entry-point create --body '{"name":"zz-probe-ep-dn","channelType":"TELEPHONY","entryPointType":"INBOUND","active":true,"maximumActiveContacts":10,"serviceLevelThreshold":30}' | jq -r '.id // empty')
[ -n "$ep" ] || fail "the entry point was not created"
dn=''
cleanup() {
  if [ -n "$dn" ]; then
    wx cc dial-number delete-dialed-mapping-id --id "$dn" >/dev/null 2>&1 || echo "FAIL: could not delete mapping $dn"
  fi
  wx cc entry-point delete --id "$ep" >/dev/null 2>&1 || echo "FAIL: could not delete entry point $ep"
}
trap cleanup EXIT

mapping=$(jq -nc --arg ep "$ep" --arg ext "$ext" --arg loc "$loc" --arg region "$region" \
  '{entryPointId: $ep, extension: $ext, location: $loc, regionId: $region}')

refused() { # label, status, output
  case $2:$3 in
    0:*) fail "$1 was accepted" ;;
    *"API error 400:"*"entryPointId: should not be null or blank"*) echo "ok: $1 refused" ;;
    *) fail "$1: $3" ;;
  esac
}

status=0; out=$(wxs cc dial-number create-dialed-mapping --body "$(echo "$mapping" | jq -c 'del(.entryPointId)')" 2>&1) || status=$?
[ "$status" -ne 0 ] || dn=$(echo "$out" | jq -r '.id // empty')
refused "a create without entryPointId" "$status" "$out"

dn=$(wx cc dial-number create-dialed-mapping --body "$mapping" | jq -r '.id // empty')
[ -n "$dn" ] || fail "a create without entryPointName failed"
echo "ok: a create without entryPointName accepted"

read=$(wx cc dial-number get-dialed-mapping-id --id "$dn")
[ "$(echo "$read" | jq '[has("entryPointName"), .entryPointId, .extension] == [false, $ep, $ext]' --arg ep "$ep" --arg ext "$ext")" = true ] ||
  fail "the read differs from what was sent: $read"
echo "ok: the read has no entryPointName"

wx cc dial-number update-dialed-mapping-id --id "$dn" --body "$read" >/dev/null || fail "an update without entryPointName failed"
echo "ok: an update without entryPointName accepted"

status=0; out=$(wxs cc dial-number update-dialed-mapping-id --id "$dn" --body "$(echo "$read" | jq -c 'del(.entryPointId)')" 2>&1) || status=$?
refused "an update without entryPointId" "$status" "$out"
