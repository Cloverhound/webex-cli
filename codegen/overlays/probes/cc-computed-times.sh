#!/bin/sh
# Webex sets a Contact Center object's createdTime and lastUpdatedTime, and a full
# update that sends them back changed is accepted: Webex keeps the createdTime it
# set and sets lastUpdatedTime itself. Shown on an auxiliary code and on an
# address book entry, sending each read back whole with both times changed.
#
# Creates a zz-probe idle code, using the organization's default idle work type,
# and a zz-probe address book with one entry; deletes them on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-computed-times.sh
set -eu
. "$(dirname "$0")/common.sh"

aux= book=
cleanup() {
  [ -z "$aux" ] || wx cc auxiliary-code delete --id "$aux" >/dev/null 2>&1 || echo "FAIL: could not delete auxiliary code $aux"
  [ -z "$book" ] || wx cc address-book delete --id "$book" >/dev/null 2>&1 || echo "FAIL: could not delete address book $book"
}
trap cleanup EXIT

# check: label, the object read before the update, the object read after it
check() {
  created=$(printf '%s' "$2" | jq '.createdTime')
  [ "$(printf '%s' "$3" | jq '.createdTime')" = "$created" ] || fail "$1: createdTime changed to $(printf '%s' "$3" | jq '.createdTime')"
  [ "$(printf '%s' "$3" | jq '.lastUpdatedTime')" != 1 ] || fail "$1: lastUpdatedTime is the value sent"
  echo "ok: $1 keeps Webex's createdTime and sets lastUpdatedTime"
}
changed='.createdTime = 1 | .lastUpdatedTime = 1 | .description = "zz-probe changed"'

work=$(wx cc work-types list --paginate | jq -r '[.[] | select(.workTypeCode == "IDLE_CODE" and .systemDefault == true)][0].id // empty')
[ -n "$work" ] || fail "no default idle work type"
aux=$(wx cc auxiliary-code create --body "$(jq -cn --arg w "$work" \
  '{name: "zz-probe-aux", active: true, defaultCode: false, workTypeCode: "IDLE_CODE", workTypeId: $w}')" | jq -r '.id // empty')
[ -n "$aux" ] || fail "the auxiliary code was not created"
before=$(wx cc auxiliary-code get --id "$aux")
wx cc auxiliary-code update --id "$aux" --body "$(printf '%s' "$before" | jq -c "$changed")" >/dev/null || fail "the auxiliary code update was refused"
after=$(wx cc auxiliary-code get --id "$aux")
[ "$(printf '%s' "$after" | jq -r .description)" = "zz-probe changed" ] || fail "the auxiliary code update did not change description"
check "an auxiliary code update" "$before" "$after"

book=$(wx cc address-book create --body '{"name":"zz-probe-ab-times","parentType":"ORGANIZATION"}' | jq -r '.id // empty')
[ -n "$book" ] || fail "the address book was not created"
entry=$(wx cc address-book create-entry --address-book-id "$book" --body '{"name":"zzprobe","number":"+15550100"}' | jq -r '.id // empty')
[ -n "$entry" ] || fail "the entry was not created"
before=$(wx cc address-book get-entry-id --address-book-id "$book" --id "$entry")
body=$(printf '%s' "$before" | jq -c '.createdTime = 1 | .lastUpdatedTime = 1 | .name = "zzprobe2"')
wx cc address-book update-entry-id --address-book-id "$book" --id "$entry" --body "$body" >/dev/null || fail "the entry update was refused"
after=$(wx cc address-book get-entry-id --address-book-id "$book" --id "$entry")
[ "$(printf '%s' "$after" | jq -r .name)" = zzprobe2 ] || fail "the entry update did not change name"
check "an address book entry update" "$before" "$after"
