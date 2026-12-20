#!/bin/sh
# A Contact Center address book entry's number holds only digits, +, -, ( and ),
# on a create or an update; Webex refuses anything else with "Phone number should
# not include spaces". Creates a zz-probe address book, which deleting removes
# with its entries, on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-address-book-number.sh
set -eu
. "$(dirname "$0")/common.sh"

book=$(wx cc address-book create --body '{"name":"zz-probe-ab","parentType":"ORGANIZATION"}' | jq -r '.id // empty')
[ -n "$book" ] || fail "the address book was not created"
trap 'wx cc address-book delete --id "$book" >/dev/null 2>&1 || echo "FAIL: could not delete address book $book"' EXIT

refused() { # label, output of a write that must be refused, its exit status
  [ "$3" -ne 0 ] || fail "$1 was accepted"
  case $2 in
    *"Phone number should not include spaces"*) echo "ok: $1 refused" ;;
    *) fail "$1: $2" ;;
  esac
}

n=0
for number in '+1 5550100' 'abc' '' '5550100x' "$(printf '+1\t5550100')"; do
  n=$((n + 1))
  status=0
  out=$(wxs cc address-book create-entry --address-book-id "$book" \
    --body "$(jq -cn --arg n "$number" --arg name "zzprobe$n" '{name: $name, number: $n}')" 2>&1) || status=$?
  refused "a create with the number \"$number\"" "$out" "$status"
done

for number in '+15550100' '+1(555)555-0100'; do
  n=$((n + 1))
  entry=$(wx cc address-book create-entry --address-book-id "$book" \
    --body "$(jq -cn --arg n "$number" --arg name "zzprobe$n" '{name: $name, number: $n}')" | jq -r '.id // empty')
  [ -n "$entry" ] || fail "the number \"$number\" was refused"
  echo "ok: the number \"$number\" accepted"
done

status=0
out=$(wxs cc address-book update-entry-id --address-book-id "$book" --id "$entry" \
  --body '{"id":"'"$entry"'","name":"zzprobe'"$n"'","number":"+1 5550100"}' 2>&1) || status=$?
refused "an update with a space in the number" "$out" "$status"
