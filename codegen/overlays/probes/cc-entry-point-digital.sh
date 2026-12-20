#!/bin/sh
# Creating a chat, email or social entry point needs assetId and imiOrgType, and
# a social one its socialChannelType. Each create below leaves one out and must
# be refused; one that is not is deleted at once.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-entry-point-digital.sh
set -eu
. "$(dirname "$0")/common.sh"

for channel in CHAT EMAIL SOCIAL_CHANNEL; do
  extra=''
  [ "$channel" = SOCIAL_CHANNEL ] && extra=',"socialChannelType":"MESSENGER"'
  body='{"name":"zz-probe-ep","channelType":"'$channel'"'$extra',"entryPointType":"INBOUND","active":true,"maximumActiveContacts":10,"serviceLevelThreshold":30}'
  status=0; out=$(wxs cc entry-point create --body "$body" 2>&1) || status=$?
  if [ "$status" -eq 0 ]; then
    id=$(echo "$out" | jq -r '.id // empty')
    wx cc entry-point delete --id "$id" >/dev/null 2>&1 || echo "FAIL: could not delete entry point $id"
    fail "$channel was created without assetId"
  fi
  case $out in
    *"assetId: should not be null or blank"*) ;;
    *) fail "$channel: $out" ;;
  esac
  case $out in
    *"imiOrgType"*) echo "ok: $channel refused without assetId and imiOrgType" ;;
    *) fail "$channel: $out" ;;
  esac
done

body='{"name":"zz-probe-ep","channelType":"SOCIAL_CHANNEL","entryPointType":"INBOUND","active":true,"maximumActiveContacts":10,"serviceLevelThreshold":30}'
status=0; out=$(wxs cc entry-point create --body "$body" 2>&1) || status=$?
if [ "$status" -eq 0 ]; then
  wx cc entry-point delete --id "$(echo "$out" | jq -r '.id // empty')" >/dev/null 2>&1 || echo "FAIL: could not delete the entry point"
  fail "SOCIAL_CHANNEL was created without socialChannelType"
fi
case $out in
  *"socialChannelType: invalid value"*) echo "ok: SOCIAL_CHANNEL refused without socialChannelType" ;;
  *) fail "SOCIAL_CHANNEL without socialChannelType: $out" ;;
esac
