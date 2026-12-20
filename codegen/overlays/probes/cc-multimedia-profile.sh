#!/bin/sh
# A Contact Center multimedia profile write needs manuallyAssignable, with its
# telephony, chat, email and social counts; pauseAndResume is not needed. Every
# zz-probe profile created is deleted on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-multimedia-profile.sh
set -eu
. "$(dirname "$0")/common.sh"
base='"name":"zz-probe-mmp","active":true,"blendingMode":"BLENDED","blendingModeEnabled":true,"chat":1,"email":1,"social":1,"telephony":1'
assignable='"manuallyAssignable":{"telephony":0,"chat":0,"email":0,"social":0}'

created=''
cleanup() { for id in $created; do wx cc multimedia-profile delete --id "$id" >/dev/null 2>&1 || echo "FAIL: could not delete profile $id"; done; }
trap cleanup EXIT

refused() { # label, output of a write that must be refused, its exit status
  [ "$3" -ne 0 ] || fail "$1 was accepted"
  case $2 in
    *"Manually Assignable missing"*) echo "ok: $1 refused" ;;
    *) fail "$1: $2" ;;
  esac
}

status=0; out=$(wxs cc multimedia-profile create --body "{$base}" 2>&1) || status=$?
if [ "$status" -eq 0 ]; then created="$created $(echo "$out" | jq -r '.id // empty')"; fi
refused "create without manuallyAssignable" "$out" "$status"

id=$(wx cc multimedia-profile create --body "{$base,$assignable}" | jq -r '.id // empty')
[ -n "$id" ] || fail "create with manuallyAssignable and without pauseAndResume"
created="$created $id"
echo "ok: create with manuallyAssignable and without pauseAndResume"

body=$(wx cc multimedia-profile get --id "$id" | jq -c 'del(.manuallyAssignable)')
status=0; out=$(wxs cc multimedia-profile update --id "$id" --body "$body" 2>&1) || status=$?
refused "update without manuallyAssignable" "$out" "$status"
