#!/bin/sh
# A Contact Center dial number mapping whose extension is changed in place leaves
# Webex Calling with the old extension: 5 minutes later it still lists the old one
# as Contact Center's, and not the new one. Deleting the mapping releases the old
# one. The update must leave out esn, or give the new extension as esn: the esn it
# read back is refused.
#
# Webex Calling lists an extension a few seconds after the write, so the other
# checks wait up to 30 seconds.
#
# Creates a zz-probe telephony entry point mapped to one free extension, changes
# the mapping to another, and deletes both on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/cc-dial-number-change.sh <location ID> <telephony region ID> <extension> <other extension>
# where the location is a Webex Calling location and no one has either extension.
set -eu
. "$(dirname "$0")/common.sh"
loc=${1:?give a Webex Calling location ID}
region=${2:?give a telephony region ID}
old=${3:?give an extension no one has}
new=${4:?give another extension no one has}

# held sets n to how many numbers Webex Calling lists with the extension, and found
# to the list. It runs in the probe's own shell, so a failed lookup fails the probe
# rather than reading as none.
held() {
  found=$(wx calling numbers get-phone-org --extension "$1") || fail "could not look up extension $1"
  n=$(printf '%s' "$found" | jq -e '.phoneNumbers | length') || fail "the lookup of extension $1 gave no list"
  case $n in ''|*[!0-9]*) fail "the lookup of extension $1 gave $n" ;; esac
}
# Webex Calling names the owner of an extension a mapping holds "Contact Center".
contact_center() { # extension
  [ "$(printf '%s' "$found" | jq -r '.phoneNumbers[0].owner.firstName')" = "Contact Center" ] ||
    fail "extension $1 is not Contact Center's: $(printf '%s' "$found" | jq -c '.phoneNumbers[0].owner')"
}
for ext in "$old" "$new"; do
  held "$ext"
  [ "$n" = 0 ] || fail "extension $ext is taken"
done

ep=$(wx cc entry-point create --body '{"name":"zz-probe-ep-dn-change","channelType":"TELEPHONY","entryPointType":"INBOUND","active":true,"maximumActiveContacts":10,"serviceLevelThreshold":30}' | jq -r '.id // empty')
[ -n "$ep" ] || fail "the entry point was not created"
dn=''
# A delete just after the create can fail, so each is tried again after a pause.
retry() { "$@" >/dev/null 2>&1 || { sleep 5; "$@" >/dev/null 2>&1; }; }
cleanup() {
  if [ -n "$dn" ]; then
    retry wx cc dial-number delete-dialed-mapping-id --id "$dn" || echo "FAIL: could not delete mapping $dn"
  fi
  retry wx cc entry-point delete --id "$ep" || echo "FAIL: could not delete entry point $ep"
}
trap cleanup EXIT

dn=$(wx cc dial-number create-dialed-mapping --body "$(jq -nc --arg ep "$ep" --arg ext "$old" --arg loc "$loc" --arg region "$region" \
  '{entryPointId: $ep, extension: $ext, location: $loc, regionId: $region}')" | jq -r '.id // empty')
[ -n "$dn" ] || fail "the mapping was not created"
becomes() { # extension, count, [tries]: waits 5 seconds a try, 6 tries by default, for Webex Calling to list it that many times
  i=0
  held "$1"
  while [ "$n" != "$2" ] && [ $i -lt "${3:-6}" ]; do sleep 5; i=$((i + 1)); held "$1"; done
  [ "$n" = "$2" ]
}
becomes "$old" 1 || fail "the mapping's extension $old is not held"
contact_center "$old"
echo "ok: the mapping holds extension $old for Contact Center"

read=$(wx cc dial-number get-dialed-mapping-id --id "$dn")
status=0
out=$(wx cc dial-number update-dialed-mapping-id --id "$dn" --body "$(printf '%s' "$read" | jq -c --arg ext "$new" '.extension = $ext')" 2>&1) || status=$?
case $status:$out in
  0:*) fail "an update with the old esn was accepted" ;;
  *"API error 400:"*"ESN should either be left blank or should be equal to routingPrefix + extension"*) echo "ok: an update with the old esn is refused" ;;
  *) fail "an update with the old esn: $out" ;;
esac
wx cc dial-number update-dialed-mapping-id --id "$dn" --body "$(printf '%s' "$read" | jq -c --arg ext "$new" '.extension = $ext | del(.esn)')" >/dev/null ||
  fail "the update without esn was refused"
[ "$(wx cc dial-number get-dialed-mapping-id --id "$dn" | jq -r .extension)" = "$new" ] || fail "the update did not change the extension"
echo "ok: the update without esn changes the extension"
if becomes "$new" 1 60; then fail "Webex Calling lists the new extension $new"; fi
echo "ok: Webex Calling doesn't list the new extension $new after 5 minutes"
held "$old"
[ "$n" = 1 ] || fail "the old extension $old was released"
contact_center "$old"
echo "ok: Webex Calling still lists the old extension $old as Contact Center's"

wx cc dial-number delete-dialed-mapping-id --id "$dn" >/dev/null || fail "the mapping delete was refused"
dn=''
becomes "$old" 0 || fail "extension $old is still held after the delete"
held "$new"
[ "$n" = 0 ] || fail "extension $new is held after the delete"
echo "ok: after the delete, Webex Calling lists neither extension"
