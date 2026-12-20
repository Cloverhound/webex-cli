#!/bin/sh
# Each entry of a new Contact Center override set needs type WORKING_HOURS or
# NON_WORKING_HOURS: UNSELECTED, which reads can return, and a missing type are
# refused. An update can't take a set entry's type back to UNSELECTED, by
# sending it or by leaving the type out. The set's latestOverride is ignored on
# a write, whatever its type. Creates zz-probe override sets and deletes them.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-override-type.sh
set -eu
. "$(dirname "$0")/common.sh"

entry='{"name":"zzprobe","startDateTime":"2027-01-05T00:00","endDateTime":"2027-01-05T23:59","workingHours":true'
created=''
trap 'for s in $created; do wx cc overrides delete --id "$s" >/dev/null 2>&1 || echo "FAIL: could not delete override set $s"; done' EXIT

refused() { # label, output of a write that must be refused, its exit status, the error text expected
  [ "$3" -ne 0 ] || fail "$1 was accepted"
  case $2 in
    *"$4"*) echo "ok: $1 refused" ;;
    *) fail "$1: $2" ;;
  esac
}
on_create='type should be WORKING_HOURS or NON_WORKING_HOURS'
on_update='type cannot be changed back to unselected state once set'

create() { # entry fields after workingHours, other set fields; prints the answer, fails as the create does
  wxs cc overrides create --body '{"name":"zz-probe-overrides","timezone":"America/New_York","overrides":['"$entry$1"'}]'"$2"'}' 2>&1
}

for label_fields in 'type UNSELECTED|,"type":"UNSELECTED"' 'no type|'; do
  label=${label_fields%%|*}; fields=${label_fields#*|}
  status=0; out=$(create "$fields" '') || status=$?
  if [ "$status" -eq 0 ]; then created="$created $(echo "$out" | jq -r '.id // empty')"; fi
  refused "a create with $label" "$out" "$status" "$on_create"
done

out=$(create ',"type":"WORKING_HOURS"' ',"latestOverride":'"$entry"',"type":"UNSELECTED"}') || fail "a create with latestOverride UNSELECTED: $out"
id=$(echo "$out" | jq -r '.id // empty')
created="$created $id"
echo "ok: a create with latestOverride UNSELECTED accepted"
[ "$(wx cc overrides get --id "$id" | jq -r '.latestOverride')" = null ] || fail "latestOverride was kept"
echo "ok: latestOverride is not kept"

for label_filter in 'type UNSELECTED|.overrides[0].type = "UNSELECTED"' 'no type|del(.overrides[0].type)'; do
  label=${label_filter%%|*}; filter=${label_filter#*|}
  status=0; out=$(wx cc overrides update --id "$id" --body "$(wx cc overrides get --id "$id" | jq -c "$filter")" 2>&1) || status=$?
  refused "an update with $label" "$out" "$status" "$on_update"
done
