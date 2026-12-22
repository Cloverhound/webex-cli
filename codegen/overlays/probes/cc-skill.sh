#!/bin/sh
# A Contact Center enum skill needs at least one enumSkillValues entry, and an
# update must not change a skill's name. serviceLevelThreshold, which the spec
# lists as required, is not: a write without it, or an update with null, sets
# it to 0.
# Creates a zz-probe text skill and deletes it on exit; an enum skill created
# by mistake is deleted at once.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-skill.sh
set -eu
. "$(dirname "$0")/common.sh"

for values in '' ',"enumSkillValues":[]'; do
  status=0
  out=$(wxs cc skill create --body '{"name":"zz-probe-skill-enum","active":true,"serviceLevelThreshold":30,"skillType":"ENUM"'"$values"'}' 2>&1) || status=$?
  if [ "$status" -eq 0 ]; then
    wx cc skill delete --id "$(echo "$out" | jq -r '.id // empty')" >/dev/null 2>&1 || echo "FAIL: could not delete the skill"
    fail "an enum skill without values${values:+ (empty list)} was created"
  fi
  case $out in
    *"Enum skill should have atleast one value"*) echo "ok: an enum skill without values${values:+ (empty list)} refused" ;;
    *) fail "enum skill without values: $out" ;;
  esac
done

id=$(wx cc skill create --body '{"name":"zz-probe-skill","active":true,"skillType":"TEXT"}' | jq -r '.id // empty')
[ -n "$id" ] || fail "a create without serviceLevelThreshold failed"
trap 'wx cc skill delete --id "$id" >/dev/null 2>&1 || echo "FAIL: could not delete skill $id"' EXIT
echo "ok: a create without serviceLevelThreshold accepted"

threshold() { # label, expected; reads the skill
  got=$(wx cc skill get --id "$id" | jq -c '.serviceLevelThreshold') || fail "could not read the skill"
  [ "$got" = "$2" ] || fail "$1: serviceLevelThreshold is $got, want $2"
  echo "ok: $1"
}
update() { # jq filter applied to the skill as read
  body=$(wx cc skill get --id "$id" | jq -c "$1") || fail "could not read the skill"
  wx cc skill update --id "$id" --body "$body" >/dev/null || fail "update $1 failed"
}
threshold "the create set serviceLevelThreshold to 0" 0
update '.serviceLevelThreshold = 30'; threshold "an update set it to 30" 30
update 'del(.serviceLevelThreshold)'; threshold "an update without it set it to 0" 0
update '.serviceLevelThreshold = 30'; threshold "an update set it to 30 again" 30
update '.serviceLevelThreshold = null'; threshold "an update with null set it to 0" 0

body=$(wx cc skill get --id "$id" | jq -c '.name = "zz-probe-skill-renamed"')
status=0; out=$(wxs cc skill update --id "$id" --body "$body" 2>&1) || status=$?
case $status:$out in
  0:*) fail "a rename was accepted" ;;
  *"name: should not be modified"*) echo "ok: a rename refused" ;;
  *) fail "rename: $out" ;;
esac
