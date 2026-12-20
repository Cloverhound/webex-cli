#!/bin/sh
# A Contact Center address book entry's number must not contain spaces. Creates
# a zz-probe address book, which deleting removes with its entries, on exit.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/cc-address-book-number.sh
set -eu
. "$(dirname "$0")/common.sh"

book=$(wx cc address-book create --body '{"name":"zz-probe-ab","parentType":"ORGANIZATION"}' | jq -r '.id // empty')
[ -n "$book" ] || fail "the address book was not created"
trap 'wx cc address-book delete --id "$book" >/dev/null 2>&1 || echo "FAIL: could not delete address book $book"' EXIT

status=0; out=$(wxs cc address-book create-entry --address-book-id "$book" --body '{"name":"zzprobe1","number":"+1 5550100"}' 2>&1) || status=$?
case $status:$out in
  0:*) fail "a number with a space was accepted" ;;
  *"Phone number should not include spaces"*) echo "ok: a number with a space refused" ;;
  *) fail "number with a space: $out" ;;
esac
wx cc address-book create-entry --address-book-id "$book" --body '{"name":"zzprobe2","number":"+15550100"}' >/dev/null
echo "ok: a number without spaces accepted"
