#!/bin/sh
# Customer Assist available agents match only the first of several names, though
# the spec says the name filter takes several. Reads only.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> \
#   probes/calling-available-agents-name.sh <location ID> <name A> <name B>
# where A and B each match some available agents in the location, and no agent
# matches both.
set -eu
. "$(dirname "$0")/common.sh"
loc=${1:?give a location ID}
a=${2:?give a name that matches some agents}
b=${3:?give another name that matches other agents}

names() { wx calling customer-assist get-available-agents --location-id "$loc" --name "$1" | jq -c '[.agents[].displayName] | sort'; }
expect() { # label, actual, expected
  [ "$2" = "$3" ] || fail "$1: got $2, want $3"
  echo "ok: $1"
}

only_a=$(names "$a"); only_b=$(names "$b")
[ "$only_a" != "[]" ] && [ "$only_b" != "[]" ] || fail "each name must match some agents"
[ "$only_a" != "$only_b" ] || fail "the names must match different agents"
expect "\"$a,$b\" matches only $a" "$(names "$a,$b")" "$only_a"
expect "\"$b,$a\" matches only $b" "$(names "$b,$a")" "$only_b"
