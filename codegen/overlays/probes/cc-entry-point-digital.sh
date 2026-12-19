#!/bin/sh
# Creating a chat, email or social entry point needs assetId and imiOrgType.
# Each create below leaves them out and must be refused; one that is not is
# deleted at once.
#
# Usage: WEBEX_PROBE_USER=<admin email> probes/cc-entry-point-digital.sh
# WEBEX names the CLI binary to test (default: webex).
set -u
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}

for channel in CHAT EMAIL SOCIAL_CHANNEL; do
  extra=''
  [ "$channel" = SOCIAL_CHANNEL ] && extra=',"socialChannelType":"MESSENGER"'
  body='{"name":"zz-probe-ep","channelType":"'$channel'"'$extra',"entryPointType":"INBOUND","active":true,"maximumActiveContacts":10,"serviceLevelThreshold":30}'
  if out=$("$webex" cc entry-point create --user "$user" --body "$body" 2>&1); then
    "$webex" cc entry-point delete --user "$user" --id "$(echo "$out" | jq -r .id)" >/dev/null 2>&1
    echo "FAIL: $channel was created without assetId"; exit 1
  fi
  case $out in
    *"assetId: should not be null or blank"*"imiOrgType"*|*"imiOrgType"*"assetId: should not be null or blank"*) echo "ok: $channel refused without assetId and imiOrgType" ;;
    *) echo "FAIL: $channel: $out"; exit 1 ;;
  esac
done
