#!/bin/sh
# A Contact Center enum skill needs at least one enumSkillValues entry, and an
# update must not change a skill's name. Creates a zz-probe text skill and
# deletes it on exit; an enum skill created by mistake is deleted at once.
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

id=$(wx cc skill create --body '{"name":"zz-probe-skill","active":true,"serviceLevelThreshold":30,"skillType":"TEXT"}' | jq -r '.id // empty')
[ -n "$id" ] || fail "the text skill was not created"
trap 'wx cc skill delete --id "$id" >/dev/null 2>&1 || echo "FAIL: could not delete skill $id"' EXIT

body=$(wx cc skill get --id "$id" | jq -c '.name = "zz-probe-skill-renamed"')
status=0; out=$(wxs cc skill update --id "$id" --body "$body" 2>&1) || status=$?
case $status:$out in
  0:*) fail "a rename was accepted" ;;
  *"name: should not be modified"*) echo "ok: a rename refused" ;;
  *) fail "rename: $out" ;;
esac
