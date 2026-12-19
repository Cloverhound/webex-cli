#!/bin/sh
# A Contact Center queue update with queueSkillRequirements null fails with 500;
# an empty list, or leaving the field out, works. Creates a zz-probe team-based
# queue and deletes it on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/cc-queue-skill-requirements.sh <team ID> <music file ID>
set -eu
. "$(dirname "$0")/common.sh"
team=${1:?give a team ID}
music=${2:?give a music-in-queue audio file ID}

id=$(wx cc contact-service-queue create --body '{"name":"zz-probe-queue","active":true,
  "channelType":"TELEPHONY","queueType":"INBOUND","queueRoutingType":"TEAM_BASED","routingType":"SKILLS_BASED",
  "skillBasedRoutingType":"BEST_AVAILABLE_AGENT","checkAgentAvailability":false,"maxActiveContacts":10,
  "maxTimeInQueue":600,"serviceLevelThreshold":30,"defaultMusicInQueueMediaFileId":"'"$music"'","queueSkillRequirements":[],
  "monitoringPermitted":false,"parkingPermitted":false,"recordingPermitted":false,"recordingAllCallsPermitted":false,
  "pauseRecordingPermitted":false,
  "callDistributionGroups":[{"order":1,"duration":0,"agentGroups":[{"teamId":"'"$team"'"}]}]}' | jq -r '.id // empty')
[ -n "$id" ] || fail "the queue was not created"
trap 'wx cc contact-service-queue delete --id "$id" >/dev/null 2>&1 || echo "FAIL: could not delete queue $id"' EXIT

update() { # jq filter applied to the queue as read; prints the answer, fails as the update does
  wx cc contact-service-queue update --id "$id" --body "$(wx cc contact-service-queue get --id "$id" | jq -c "$1")" 2>&1
}

status=0; out=$(update '.queueSkillRequirements = null') || status=$?
case $status:$out in
  0:*) fail "queueSkillRequirements null was accepted" ;;
  *"API error 500"*) echo "ok: queueSkillRequirements null answered 500" ;;
  *) fail "queueSkillRequirements null: $out" ;;
esac
out=$(update '.queueSkillRequirements = []') || fail "queueSkillRequirements []: $out"
echo "ok: queueSkillRequirements [] accepted"
out=$(update 'del(.queueSkillRequirements)') || fail "queueSkillRequirements left out: $out"
echo "ok: queueSkillRequirements left out accepted"
