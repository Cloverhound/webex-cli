#!/bin/sh
# Where SCIM users and groups and Contact Center function details name their
# organization. Reads only: each field must name the organization the request
# named.
#
# Usage: WEBEX_PROBE_USER=<admin email> WEBEX_PROBE_ORG=<org UUID> probes/org-in-answer.sh
set -eu
. "$(dirname "$0")/common.sh"
ext='urn:scim:schemas:extension:cisco:webexidentity:2.0'

check() { # label, value
  [ "$2" = "$org" ] || fail "$1 is '$2'"
  echo "ok: $1"
}

users=$(wx admin scim-2-users search --count 1)
check "Users Resources[]/$ext:User/meta/organizationId" "$(echo "$users" | jq -r --arg e "$ext:User" '.Resources[0][$e].meta.organizationId')"
id=$(echo "$users" | jq -r '.Resources[0].id')
check "Users/{id} $ext:User/meta/organizationId" \
  "$(wx admin scim-2-users get --user-id "$id" | jq -r --arg e "$ext:User" '.[$e].meta.organizationId')"

groups=$(wx admin scim-2-groups search --count 1)
check "Groups Resources[]/$ext:Group/meta/organizationId" "$(echo "$groups" | jq -r --arg e "$ext:Group" '.Resources[0][$e].meta.organizationId')"
id=$(echo "$groups" | jq -r '.Resources[0].id')
check "Groups/{id} $ext:Group/meta/organizationId" \
  "$(wx admin scim-2-groups get --group-id "$id" | jq -r --arg e "$ext:Group" '.[$e].meta.organizationId')"

id=$(wx cc functions list | jq -r '.data[0].id')
check "functions/{id} fnMetadata/orgId" "$(wx cc functions get --id "$id" | jq -r '.fnMetadata.orgId')"
