#!/bin/sh
# Where SCIM users and groups and Contact Center function details name their
# organization. Reads only: prints each field's value next to the organization
# the request named, which must be the same.
#
# Usage: WEBEX_PROBE_USER=<admin email> probes/org-in-answer.sh <org UUID>
# WEBEX names the CLI binary to test (default: webex).
set -eu
webex=${WEBEX:-webex}
user=${WEBEX_PROBE_USER:?set WEBEX_PROBE_USER to the admin to run as}
org=${1:?give the organization UUID}
ext='urn:scim:schemas:extension:cisco:webexidentity:2.0'

check() { # label, value
  if [ "$2" = "$org" ]; then echo "ok: $1"; else echo "FAIL: $1 is '$2'"; exit 1; fi
}

users=$("$webex" admin scim-2-users search --user "$user" --count 1)
check "Users Resources[]/$ext:User/meta/organizationId" "$(echo "$users" | jq -r --arg e "$ext:User" '.Resources[0][$e].meta.organizationId')"
id=$(echo "$users" | jq -r '.Resources[0].id')
check "Users/{id} $ext:User/meta/organizationId" \
  "$("$webex" admin scim-2-users get --user "$user" --user-id "$id" | jq -r --arg e "$ext:User" '.[$e].meta.organizationId')"

groups=$("$webex" admin scim-2-groups search --user "$user" --count 1)
check "Groups Resources[]/$ext:Group/meta/organizationId" "$(echo "$groups" | jq -r --arg e "$ext:Group" '.Resources[0][$e].meta.organizationId')"
id=$(echo "$groups" | jq -r '.Resources[0].id')
check "Groups/{id} $ext:Group/meta/organizationId" \
  "$("$webex" admin scim-2-groups get --user "$user" --group-id "$id" | jq -r --arg e "$ext:Group" '.[$e].meta.organizationId')"

id=$("$webex" cc functions list --user "$user" | jq -r '.data[0].id')
check "functions/{id} fnMetadata/orgId" "$("$webex" cc functions get --user "$user" --id "$id" | jq -r '.fnMetadata.orgId')"
