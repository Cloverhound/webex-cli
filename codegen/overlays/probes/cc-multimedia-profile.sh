#!/bin/sh
# A Contact Center multimedia profile write needs manuallyAssignable, with its
# telephony, chat, email and social counts; pauseAndResume is not needed. The
# zz-probe profile created is deleted on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> probes/cc-multimedia-profile.sh
# WEBEX names the CLI binary to test (default: webex).
set -eu
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}
base='"name":"zz-probe-mmp","active":true,"blendingMode":"BLENDED","blendingModeEnabled":true,"chat":1,"email":1,"social":1,"telephony":1'
assignable='"manuallyAssignable":{"telephony":0,"chat":0,"email":0,"social":0}'

refused() { # label, command...
  label=$1; shift
  if out=$("$@" 2>&1); then echo "FAIL: $label was accepted"; exit 1; fi
  case $out in
    *"Manually Assignable missing"*) echo "ok: $label refused" ;;
    *) echo "FAIL: $label: $out"; exit 1 ;;
  esac
}

refused "create without manuallyAssignable" "$webex" cc multimedia-profile create --user "$user" --body "{$base}"
id=$("$webex" cc multimedia-profile create --user "$user" --body "{$base,$assignable}" | jq -r .id)
trap '"$webex" cc multimedia-profile delete --user "$user" --id "$id" >/dev/null 2>&1' EXIT
echo "ok: create with manuallyAssignable and without pauseAndResume"

read=$("$webex" cc multimedia-profile get --user "$user" --id "$id")
refused "update without manuallyAssignable" "$webex" cc multimedia-profile update --user "$user" --id "$id" \
  --body "$(echo "$read" | jq -c 'del(.manuallyAssignable)')"
