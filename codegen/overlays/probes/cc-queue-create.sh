#!/bin/sh
# Creating a Contact Center telephony queue needs defaultMusicInQueueMediaFileId,
# and a team-based queue, inbound or outbound, at least one call distribution
# group. Each create below leaves one out and must be refused; one that is not
# is deleted at once.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/cc-queue-create.sh <team ID> <music file ID>
set -eu
. "$(dirname "$0")/common.sh"
team=${1:?give a team ID}
music=${2:?give a music-in-queue audio file ID}

refused() { # label, expected error text, body
  status=0; out=$(wxs cc contact-service-queue create --body "$3" 2>&1) || status=$?
  if [ "$status" -eq 0 ]; then
    wx cc contact-service-queue delete --id "$(echo "$out" | jq -r '.id // empty')" >/dev/null 2>&1 || echo "FAIL: could not delete the queue"
    fail "$1 was created"
  fi
  case $out in
    *"$2"*) echo "ok: $1 refused" ;;
    *) fail "$1: $out" ;;
  esac
}

queue() { # queue type, extra fields
  echo '{"name":"zz-probe-queue","active":true,"channelType":"TELEPHONY","queueType":"'"$1"'","queueRoutingType":"TEAM_BASED",
    "routingType":"LONGEST_AVAILABLE_AGENT","checkAgentAvailability":false,"maxActiveContacts":10,"maxTimeInQueue":600,
    "serviceLevelThreshold":30,"queueSkillRequirements":[],"monitoringPermitted":false,"parkingPermitted":false,
    "recordingPermitted":false,"recordingAllCallsPermitted":false,"pauseRecordingPermitted":false'"$2"'}'
}
groups=',"callDistributionGroups":[{"order":1,"duration":0,"agentGroups":[{"teamId":"'"$team"'"}]}]'
with_music=',"defaultMusicInQueueMediaFileId":"'"$music"'"'

refused "a telephony queue without music" "defaultMusicInQueueMediaFileId: should not be null or blank" "$(queue INBOUND "$groups")"
refused "an inbound team-based queue without a distribution group" "Atleast one CallDistributionGroup is mandatory" "$(queue INBOUND "$with_music")"
refused "an outbound team-based queue without a distribution group" "Atleast one CallDistributionGroup is mandatory" "$(queue OUTBOUND "$with_music")"
