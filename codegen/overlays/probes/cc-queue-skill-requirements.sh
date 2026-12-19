#!/bin/sh
# A Contact Center queue update with queueSkillRequirements null fails with 500;
# an empty list, or leaving the field out, works. Creates a zz-probe team-based
# queue and deletes it on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> probes/cc-queue-skill-requirements.sh <team ID> <music file ID>
# WEBEX names the CLI binary to test (default: webex).
set -eu
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}
team=${1:?give a team ID}
music=${2:?give a music-in-queue audio file ID}

id=$("$webex" cc contact-service-queue create --user "$user" --body '{"name":"zz-probe-queue","active":true,
  "channelType":"TELEPHONY","queueType":"INBOUND","queueRoutingType":"TEAM_BASED","routingType":"SKILLS_BASED",
  "skillBasedRoutingType":"BEST_AVAILABLE_AGENT","checkAgentAvailability":false,"maxActiveContacts":10,
  "maxTimeInQueue":600,"serviceLevelThreshold":30,"defaultMusicInQueueMediaFileId":"'"$music"'","queueSkillRequirements":[],
  "monitoringPermitted":false,"parkingPermitted":false,"recordingPermitted":false,"recordingAllCallsPermitted":false,
  "pauseRecordingPermitted":false,
  "callDistributionGroups":[{"order":1,"duration":0,"agentGroups":[{"teamId":"'"$team"'"}]}]}' | jq -r '.id // empty')
[ -n "$id" ] || { echo "FAIL: the queue was not created"; exit 1; }
trap '"$webex" cc contact-service-queue delete --user "$user" --id "$id" >/dev/null 2>&1' EXIT

update() { # label, jq filter applied to the queue as read
  "$webex" cc contact-service-queue update --user "$user" --id "$id" \
    --body "$("$webex" cc contact-service-queue get --user "$user" --id "$id" | jq -c "$2")" 2>&1
}
case $(update null '.queueSkillRequirements = null') in
  *"API error 500"*) echo "ok: queueSkillRequirements null answered 500" ;;
  *) echo "FAIL: queueSkillRequirements null was not refused with 500"; exit 1 ;;
esac
update empty '.queueSkillRequirements = []' >/dev/null && echo "ok: queueSkillRequirements [] accepted"
update omitted 'del(.queueSkillRequirements)' >/dev/null && echo "ok: queueSkillRequirements left out accepted"
