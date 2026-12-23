#!/bin/sh
# Which Contact Center lists the IDs in these fields come from:
#
# - a queue's callDistributionGroups[].agentGroups[].teamId, from the team list;
# - an entry point's flowId, from the flow list;
# - a dial number's entryPointId, from the entry point list.
#
# Reads only: every value the organization's objects hold must be an ID in the
# list, and each field must hold at least one value. Queues are read one by one,
# since the queue list leaves out callDistributionGroups.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-references.sh
set -eu
. "$(dirname "$0")/common.sh"

within() { # label, the values as a JSON list, the list's IDs as a JSON list
  n=$(printf '%s' "$2" | jq length)
  [ "$n" -gt 0 ] || fail "$1: no object holds a value"
  missing=$(jq -cn --argjson v "$2" --argjson ids "$3" '$v - $ids')
  [ "$missing" = '[]' ] || fail "$1: $missing are not in the list"
  echo "ok: $1: all $n values are in the list"
}

teams=$(wx cc team list --paginate | jq -c '[.[].id]')
values='[]'
for q in $(wx cc contact-service-queue list --paginate | jq -r '.[] | select(.queueRoutingType == "TEAM_BASED") | .id'); do
  values=$(wx cc contact-service-queue get --id "$q" |
    jq -c --argjson v "$values" '$v + [.callDistributionGroups[]?.agentGroups[]?.teamId | select(. != null)] | unique')
done
within "queue teamId" "$values" "$teams"

flows=$(wx cc flow list --paginate | jq -c '[.[].id]')
values=$(wx cc entry-point list --paginate | jq -c '[.[].flowId | select(. != null and . != "")] | unique')
within "entry point flowId" "$values" "$flows"

entries=$(wx cc entry-point list --paginate | jq -c '[.[].id]')
values=$(wx cc dial-number list-dialed-mapping --paginate | jq -c '[.[].entryPointId | select(. != null)] | unique')
within "dial number entryPointId" "$values" "$entries"
