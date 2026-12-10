---
name: webex-cli/admin
description: "Webex Admin commands: people, organizations, licenses, roles, groups, reports, events, recordings, and SCIM 2.0 user/group management."
---

# Webex Admin

Commands: `webex admin <resource> <action> [flags]`

Requires admin-level token scopes (`spark-admin:*`). Partner admins managing multiple orgs use `--organization <orgId>` to target a specific org.

## Resources

| Resource | Operations |
|---|---|
| `people` | list, get-person, get-my-own, create-person, update-person, delete-person |
| `organizations` | list, get, delete |
| `licenses` | list, get-license, assign-users |
| `roles` | list, get |
| `groups` | list-search, get, create, update, delete, get-members |
| `reports` | list, get, create, delete |
| `report-templates` | list |
| `events` | list, get |
| `recordings` | list, list-admin-compliance-officer, get, delete, delete-admin |
| `scim-2-users` | search, get, get-me, create, update-put, update-patch, delete |
| `scim-2-groups` | search, get, create, update-put, update-patch, delete, get-members |
| `hybrid-clusters` | list, get |
| `hybrid-connectors` | list, get |
| `authorizations` | list-user, delete, delete-org-client-id, get-expiration-status-token |
| `service-apps` | create-access-token |

## People

```bash
# List people
webex admin people list [flags]
  --email <email>            # exact email match
  --display-name <name>      # starts-with name search
  --location-id <id>         # people in a calling location
  --id <id1,id2,...>         # up to 85 person IDs
  --max <n>                  # max per page (≤100 with --calling-data)
  --calling-data true        # include calling configuration
  --roles <roleId,...>       # filter by role IDs
  --exclude-status true      # omit presence/status (improves performance)
  --paginate

# Get / manage
webex admin people get-person --person-id <id>
webex admin people get-my-own

webex admin people create-person --body '{
  "emails": ["user@example.com"],
  "displayName": "Jane Doe",
  "firstName": "Jane",
  "lastName": "Doe",
  "orgId": "<orgId>",
  "roles": ["<roleId>"],
  "licenses": ["<licenseId>"]
}'
webex admin people create-person --calling-data true --body '{...}'

webex admin people update-person --person-id <id> --body '{...}'
webex admin people delete-person --person-id <id>
```

## Organizations

```bash
webex admin organizations list
webex admin organizations get --org-id <id>
webex admin organizations delete --org-id <id>
```

## Licenses

```bash
# List all licenses in the org
webex admin licenses list

# Get details of a specific license
webex admin licenses get-license --license-id <id>

# Assign a license to a user, by the license ID from licenses list
webex admin licenses assign-users --body '{
  "email": "user@example.com",
  "licenses": [{"id": "<license id>", "operation": "add"}]
}'
```

## Roles

```bash
webex admin roles list
webex admin roles get --role-id <id>
```

## Groups

```bash
# List and search groups
webex admin groups list-search [flags]
  --filter <expr>            # filter by displayName: eq (equal) or sw (starts with)
  --count <n>                # results per page
  --start-index <n>          # 1-based pagination offset
  --sort-by displayName
  --sort-order ascending|descending
  --include-members true     # include up to 500 members in response

webex admin groups get --group-id <id>
webex admin groups get-members --group-id <id>

webex admin groups create --body '{"displayName":"Admins","members":[{"value":"<personId>"}]}'
webex admin groups update --group-id <id> --body '{...}'
webex admin groups delete --group-id <id>
```

## Reports

```bash
# List available reports
webex admin reports list

# Get a report (may need polling until status = done)
webex admin reports get --report-id <id>

# Create a report (use template ID from report-templates list)
webex admin reports create --body '{"templateId":"<id>","siteList":"company.webex.com"}'

# List available report templates
webex admin report-templates list

# Delete
webex admin reports delete --report-id <id>
```

## Events (Admin Audit)

```bash
webex admin events list [flags]
  --resource <resource>      # e.g. messages, rooms, memberships
  --type <type>              # e.g. created, updated, deleted
  --actor-id <personId>      # events performed by this person
  --from <ISO8601>
  --to <ISO8601>
  --last <duration>          # e.g. 24h, 7d
  --max <n>                  # max 1000 per page
  --paginate

webex admin events get --event-id <id>
```

**Note:** `webex admin events` returns compliance/admin audit events. For messaging-specific events (messages sent/deleted/etc.), use `webex messaging events list`.

## Recordings (Admin)

```bash
# List own recordings
webex admin recordings list [flags]
  --from <ISO8601>
  --to <ISO8601>
  --last <duration>
  --meeting-id <id>
  --topic <text>
  --status available|deleted|purged
  --max <n>                  # max 100 per page

# List ALL org recordings (admin/compliance, max 30-day window)
webex admin recordings list-admin-compliance-officer [same flags]

webex admin recordings get --recording-id <id>
webex admin recordings delete --recording-id <id>
webex admin recordings delete-admin --recording-id <id>    # admin-level delete

# Recycle bin management
webex admin recordings move-recycle-bin --body '{"recordingIds":["<id>"]}'
webex admin recordings restore-recycle-bin --body '{"recordingIds":["<id>"]}'
webex admin recordings purge-recycle-bin --body '{"recordingIds":["<id>"]}'
```

## SCIM 2.0 Users

For automated user provisioning with SCIM-compliant identity providers.

```bash
# Search users
webex admin scim-2-users search [flags]
  --filter <scim-filter>     # e.g. 'userName eq "user@example.com"'
  --count <n>                # results per page (default 100)
  --start-index <n>          # 1-based offset (default 1)
  --sort-by userName|id|meta.lastModified
  --sort-order ascending|descending
  --attributes <list>        # comma-separated attribute list to return
  --return-groups true       # include group membership

webex admin scim-2-users get --user-id <id>
webex admin scim-2-users get-me

# Create
webex admin scim-2-users create --body '{
  "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
  "userName": "user@example.com",
  "name": {"givenName": "Jane", "familyName": "Doe"},
  "emails": [{"value": "user@example.com", "type": "work", "primary": true}]
}'

# Full replace (PUT) vs partial update (PATCH)
webex admin scim-2-users update-put --user-id <id> --body '{...}'
webex admin scim-2-users update-patch --user-id <id> --body '{
  "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
  "Operations": [{"op": "replace", "path": "displayName", "value": "Jane Smith"}]
}'

webex admin scim-2-users delete --user-id <id>
```

## SCIM 2.0 Groups

```bash
webex admin scim-2-groups search [--filter <expr>] [--count <n>] [--start-index <n>]
webex admin scim-2-groups get --group-id <id>
webex admin scim-2-groups get-members --group-id <id>
webex admin scim-2-groups create --body '{"displayName":"IT Admins","members":[{"value":"<userId>"}]}'
webex admin scim-2-groups update-put --group-id <id> --body '{...}'
webex admin scim-2-groups update-patch --group-id <id> --body '{...}'
webex admin scim-2-groups delete --group-id <id>
```

## Hybrid and Infrastructure

```bash
# Hybrid clusters and connectors
webex admin hybrid-clusters list
webex admin hybrid-clusters get --hybrid-cluster-id <id>
webex admin hybrid-connectors list
webex admin hybrid-connectors get --connector-id <id>

# Authorizations (OAuth integrations) of one user
webex admin authorizations list-user --person-email <email>
webex admin authorizations list-user --person-id <id>

# Service apps: get an access token for an organization that authorized the app
webex admin service-apps create-access-token --application-id <id> \
  --client-id <id> --client-secret <secret> --target-org-id <orgId>
```

## Key Gotchas

1. **`admin people list` vs `calling people list`** — both exist but `admin people list` operates on the Webex user directory (all users); `calling people list` returns users specifically provisioned for Calling. Use `--calling-data true` on admin list to get calling details.

2. **Admin recordings 30-day limit** — `recordings list-admin-compliance-officer` enforces a **30-day** window. Use multiple requests with overlapping ranges to cover longer periods.

3. **SCIM `update-put` replaces the entire user** — omit any attribute to unset it. Use `update-patch` to make surgical changes without affecting unspecified attributes.

4. **`events list` vs `admin-audit list`** — `webex admin events list` returns admin/compliance events. `webex admin admin-audit list` (if present) is a separate endpoint. Always verify the `--resource` and `--type` values against the actual event types in your org.

5. **License assignment** — `licenses assign-users` takes license IDs, not SKU names. A license ID is the base64 of a URI such as `ciscospark://us/LICENSE/<org UUID>:<SKU>_<subscription ID>`; Contact Center Standard Agent is SKU `CJPSTD` and Premium Agent `CJPPRM`. When an organization has more than one subscription of a license, decode the IDs on a user who already has it to find which subscription to use. The response can show the old licenses, so read the person back.

6. **Partner admins** — use `--organization <orgId>` global flag to manage a customer org. The org ID can be base64 or UUID format; the CLI auto-decodes.

## Refreshed administration APIs

`archive-users query` retrieves archived users. `identity-org update-authentication-configuration-settings` and `identity-org update-password-policy` update organization identity policies. Check each command's help for required schemas and authorization.

`recordings query` and `recordings query-admin-compliance-officer` accept recording search filters in a JSON request body. These are POST requests, including when used through MCP. Calling quality statistics are available under `webex calling metrics get-call-quality-stats`.

<!-- codegen:start -->
## Command Reference

> Auto-generated from Postman collections and the notes in codegen/operation_notes.py. Run `make codegen` to update.
> Organization defaults to the authenticated account; use `--organization` to override.

### admin-audit

| Command | Flags |
|---|---|
| `list-events` | `--org-id`, `--from`, `--to`, `--actor-id`, `--max`, `--offset`, `--event-categories`, `--last` |
| `list-event-categories` | — |

### authorizations

| Command | Flags |
|---|---|
| `list-user` | `--person-id`, `--person-email` |
| `get-expiration-status-token` | — |
| `delete-org-client-id` | `--client-id`, `--org-id` |
| `delete` | `--authorization-id` *(required)* |

### classifications

| Command | Flags |
|---|---|
| `list` | — |

### data-sources

| Command | Flags |
|---|---|
| `get-all` | — |
| `get-schemas` | — |
| `get-schema` | `--schema-id` *(required)* |
| `get` | `--data-source-id` *(required)* |
| `register` | `--audience`, `--nonce`, `--schema-id`, `--subject`, `--token-lifetime-minutes`, `--url`, `--body`, `--body-file` |
| `update` | `--data-source-id` *(required)*, `--audience`, `--error-message`, `--nonce`, `--schema-id`, `--status`, `--subject`, `--token-lifetime-minutes`, `--url`, `--body`, `--body-file` |
| `delete` | `--data-source-id` *(required)* |

### domain-management

| Command | Flags |
|---|---|
| `get-verification-token` | `--domain`, `--body`, `--body-file` |
| `verify` | `--domain`, `--claim-domain`, `--reserve-domain`, `--body`, `--body-file` |
| `claim` | `--body` *(example in `--help`)*, `--body-file` |
| `unverify` | `--domain`, `--remove-pending`, `--body`, `--body-file` |
| `unclaim` | `--domain`, `--body`, `--body-file` |

### identity-org

| Command | Flags |
|---|---|
| `get` | — |
| `generate-otp` | `--user-id` *(required)* |
| `update` | `--schemas`, `--display-name`, `--preferred-language`, `--body`, `--body-file` |
| `update-authentication-configuration-settings` | `--schemas`, `--remember-my-login-id`, `--remember-my-login-id-duration`, `--mfa-enabled`, `--body`, `--body-file` |
| `update-password-policy` | `--schemas`, `--minimum-numeric`, `--minimum-cap-alpha`, `--minimum-low-alpha`, `--minimum-special`, `--minimum-length`, `--history-count`, `--max-password-age`, `--not-acceptable-strings`, `--body`, `--body-file` |

### events

| Command | Flags |
|---|---|
| `list` | `--resource`, `--type`, `--actor-id`, `--from`, `--to`, `--max`, `--service-type`, `--last` |
| `get` | `--event-id` *(required)* |

### groups

| Command | Flags |
|---|---|
| `list-search` | `--org-id`, `--filter`, `--attributes`, `--sort-by`, `--sort-order`, `--include-members`, `--start-index`, `--count` |
| `get` | `--group-id` *(required)*, `--include-members` |
| `get-members` | `--group-id` *(required)*, `--start-index`, `--count` |
| `create` | `--body` *(example in `--help`)*, `--body-file` |
| `update` | `--group-id` *(required)*, `--body` *(example in `--help`)*, `--body-file` |
| `delete` | `--group-id` *(required)* |

### guest-management

| Command | Flags |
|---|---|
| `get-count` | — |
| `create` | `--subject`, `--display-name`, `--body`, `--body-file` |

### analytics

| Command | Flags |
|---|---|
| `historical-data-related-messaging` | `--from`, `--to`, `--last` |
| `historical-data-related-room-devices` | `--from`, `--to`, `--last` |
| `historical-data-related-meetings` | `--site-url`, `--from`, `--to`, `--last` |

### hybrid-clusters

| Command | Flags |
|---|---|
| `list` | `--org-id` |
| `get` | `--hybrid-cluster-id` *(required)*, `--org-id` |

### hybrid-connectors

| Command | Flags |
|---|---|
| `list` | `--org-id` |
| `get` | `--connector-id` *(required)* |

### licenses

| Command | Flags |
|---|---|
| `list` | `--org-id` |
| `get-license` | `--license-id` *(required)*, `--include-assigned-to`, `--next`, `--limit` |
| `assign-users` | `--body` *(example in `--help`)*, `--body-file` |

- `assign-users`: Each license is given by its ID: `{"email": "<email>", "licenses": [{"id": "<license ID>", "operation": "add"}]}`. `admin licenses list` gives each license's ID, name and subscription. An organization can have more than one subscription of a license, each with its own ID; to use the one other users have, read their license IDs with `admin people list --email`. The response can still list the user's old licenses, so read the person back to confirm the change.

### meeting-qualities

| Command | Flags |
|---|---|
| `get` | `--meeting-id`, `--max`, `--offset` |

### org-contacts

| Command | Flags |
|---|---|
| `get` | `--contact-id` *(required)* |
| `list` | `--keyword`, `--source`, `--limit`, `--group-ids` |
| `create` | `--body` *(example in `--help`)*, `--body-file` |
| `bulk-create-update` | `--body` *(example in `--help`)*, `--body-file` |
| `bulk-delete` | `--schemas`, `--object-ids`, `--body`, `--body-file` |
| `update` | `--contact-id` *(required)*, `--body` *(example in `--help`)*, `--body-file` |
| `delete` | `--contact-id` *(required)* |

### organizations

| Command | Flags |
|---|---|
| `list` | — |
| `get` | — |
| `delete` | — |

### partner-administrators

| Command | Flags |
|---|---|
| `get-all-customers-managed-admin` | `--managed-by` |
| `get-all-admins-assigned-customer` | — |
| `assign-admin-customer` | `--person-id` *(required)* |
| `unassign-admin-customer` | `--person-id` *(required)* |
| `revoke-all-admin-roles-person-id` | `--person-id` *(required)* |

### partner-reports-templates

| Command | Flags |
|---|---|
| `list` | `--service`, `--template-id`, `--from`, `--to`, `--region-id`, `--on-behalf-of-sub-partner-org-id`, `--last` |
| `get` | `--report-id` *(required)*, `--on-behalf-of-sub-partner-org-id` |
| `list-2` | `--on-behalf-of-sub-partner-org-id` |
| `create` | `--on-behalf-of-sub-partner-org-id`, `--template-id`, `--start-date`, `--end-date`, `--region-id`, `--body`, `--body-file` |
| `delete` | `--report-id` *(required)*, `--on-behalf-of-sub-partner-org-id` |

### people

| Command | Flags |
|---|---|
| `list` | `--email`, `--display-name`, `--id`, `--org-id`, `--roles`, `--calling-data`, `--location-id`, `--max`, `--exclude-status` |
| `get-person` | `--person-id` *(required)*, `--calling-data` |
| `get-my-own` | `--calling-data` |
| `create-person` | `--calling-data`, `--min-response`, `--body` *(example in `--help`)*, `--body-file` |
| `update-person` | `--person-id` *(required)*, `--calling-data`, `--show-all-types`, `--min-response`, `--body` *(example in `--help`)*, `--body-file` |
| `delete-person` | `--person-id` *(required)* |

### recording-report

| Command | Flags |
|---|---|
| `list-audit-summaries` | `--max`, `--from`, `--to`, `--host-email`, `--site-url`, `--last` |
| `get-audit` | `--recording-id`, `--host-email`, `--max` |
| `list-meeting-archive-summaries` | `--max`, `--from`, `--to`, `--site-url`, `--last` |
| `get-meeting-archive` | `--archive-id` *(required)* |

### recordings

| Command | Flags |
|---|---|
| `list` | `--max`, `--from`, `--to`, `--meeting-id`, `--host-email`, `--site-url`, `--integration-tag`, `--topic`, `--format`, `--service-type`, `--status`, `--last` |
| `list-admin-compliance-officer` | `--max`, `--from`, `--to`, `--meeting-id`, `--site-url`, `--integration-tag`, `--topic`, `--format`, `--service-type`, `--status`, `--last` |
| `get` | `--recording-id` *(required)*, `--host-email` |
| `list-group` | `--person-id`, `--max`, `--from`, `--to`, `--site-url`, `--integration-tag`, `--format`, `--service-type`, `--last` |
| `get-group` | `--recording-id` *(required)*, `--person-id` |
| `move-recycle-bin` | `--host-email`, `--recording-ids`, `--site-url`, `--body`, `--body-file` |
| `restore-recycle-bin` | `--host-email`, `--restore-all`, `--recording-ids`, `--site-url`, `--body`, `--body-file` |
| `purge-recycle-bin` | `--host-email`, `--purge-all`, `--recording-ids`, `--site-url`, `--body`, `--body-file` |
| `share` | `--recording-id` *(required)*, `--host-email`, `--add-emails`, `--remove-emails`, `--send-email`, `--body`, `--body-file` |
| `share-link` | `--host-email`, `--web-share-link`, `--add-emails`, `--remove-emails`, `--send-email`, `--body`, `--body-file` |
| `query` | `--max`, `--from`, `--to`, `--meeting-id`, `--site-url`, `--integration-tag`, `--host-email`, `--topic`, `--format`, `--service-type`, `--status`, `--body`, `--body-file` |
| `query-admin-compliance-officer` | `--max`, `--from`, `--to`, `--meeting-id`, `--site-url`, `--integration-tag`, `--topic`, `--format`, `--service-type`, `--status`, `--timezone`, `--body`, `--body-file` |
| `delete-admin` | `--recording-id` *(required)* |
| `delete` | `--recording-id` *(required)*, `--host-email`, `--reason`, `--comment`, `--body`, `--body-file` |

### report-templates

| Command | Flags |
|---|---|
| `list` | — |

### reports

| Command | Flags |
|---|---|
| `list` | `--report-id`, `--service`, `--template-id`, `--from`, `--to`, `--last` |
| `get` | `--report-id` *(required)* |
| `create` | `--template-id`, `--start-date`, `--end-date`, `--site-list`, `--time-zone`, `--body`, `--body-file` |
| `delete` | `--report-id` *(required)* |

### resource-memberships

| Command | Flags |
|---|---|
| `list-group` | `--license-id`, `--person-id`, `--person-org-id`, `--status`, `--max` |
| `get-group` | `--resource-group-membership-id` *(required)* |
| `list-group-v2` | `--license-id`, `--id`, `--org-id`, `--status`, `--type`, `--max` |
| `update-group` | `--resource-group-membership-id` *(required)*, `--resource-group-id`, `--license-id`, `--person-id`, `--person-org-id`, `--status`, `--body`, `--body-file` |

### resource-groups

| Command | Flags |
|---|---|
| `list` | `--org-id` |
| `get` | `--resource-group-id` *(required)* |

### roles

| Command | Flags |
|---|---|
| `list` | — |
| `get` | `--role-id` *(required)* |

### scim-2-bulk

| Command | Flags |
|---|---|
| `user-api` | `--body` *(example in `--help`)*, `--body-file` |

### scim-2-groups

| Command | Flags |
|---|---|
| `search` | `--filter`, `--attributes`, `--excluded-attributes`, `--sort-by`, `--sort-order`, `--start-index`, `--count`, `--include-members`, `--member-type` |
| `get` | `--group-id` *(required)*, `--excluded-attributes` |
| `get-members` | `--group-id` *(required)*, `--start-index`, `--count`, `--member-type` |
| `create` | `--body` *(example in `--help`)*, `--body-file` |
| `update-put` | `--group-id` *(required)*, `--body` *(example in `--help`)*, `--body-file` |
| `update-patch` | `--group-id` *(required)*, `--body` *(example in `--help`)*, `--body-file` |
| `delete` | `--group-id` *(required)* |

### scim-2-users

| Command | Flags |
|---|---|
| `search` | `--filter`, `--attributes`, `--excluded-attributes`, `--sort-by`, `--sort-order`, `--start-index`, `--count`, `--return-groups`, `--include-group-details`, `--group-usage-types` |
| `get` | `--user-id` *(required)* |
| `get-me` | — |
| `create` | `--body` *(example in `--help`)*, `--body-file` |
| `update-put` | `--user-id` *(required)*, `--body` *(example in `--help`)*, `--body-file` |
| `update-patch` | `--user-id` *(required)*, `--body` *(example in `--help`)*, `--body-file` |
| `delete` | `--user-id` *(required)* |

### security-audit

| Command | Flags |
|---|---|
| `list-events` | `--org-id`, `--start-time`, `--end-time`, `--actor-id`, `--max`, `--event-categories` |

### settings

| Command | Flags |
|---|---|
| `get-org` | `--setting-key` *(required)* |
| `create-update-org` | `--key`, `--value`, `--body`, `--body-file` |

### partner-tags

| Command | Flags |
|---|---|
| `get-all-customer` | `--type` |
| `get-customer-org` | — |
| `get-all-customers-set` | `--tags`, `--max` |
| `subscription-list-name-set` | `--tags`, `--max` |
| `get-subscription` | `--subscription-id` *(required)* |
| `create-replace-customer-provided-ones` | `--body` *(example in `--help`)*, `--body-file` |
| `create-replace-subscription-provided-ones` | `--subscription-id` *(required)*, `--body` *(example in `--help`)*, `--body-file` |

### workspace-locations

| Command | Flags |
|---|---|
| `list` | `--org-id`, `--display-name`, `--address`, `--country-code`, `--city-name` |
| `get` | `--location-id` *(required)* |
| `list-floors` | `--location-id` *(required)* |
| `get-floor` | `--location-id` *(required)*, `--floor-id` *(required)* |
| `create` | `--display-name`, `--address`, `--country-code`, `--latitude`, `--longitude`, `--city-name`, `--notes`, `--body`, `--body-file` |
| `create-floor` | `--location-id` *(required)*, `--floor-number`, `--display-name`, `--body`, `--body-file` |
| `update` | `--location-id` *(required)*, `--display-name`, `--address`, `--country-code`, `--latitude`, `--longitude`, `--id`, `--city-name`, `--notes`, `--body`, `--body-file` |
| `update-floor` | `--location-id` *(required)*, `--floor-id` *(required)*, `--floor-number`, `--display-name`, `--body`, `--body-file` |
| `delete` | `--location-id` *(required)* |
| `delete-floor` | `--location-id` *(required)*, `--floor-id` *(required)* |

### workspace-metrics

| Command | Flags |
|---|---|
| `workspace-metrics` | `--workspace-id`, `--metric-name`, `--aggregation`, `--from`, `--to`, `--unit`, `--sort-by`, `--last` |
| `duration` | `--workspace-id`, `--aggregation`, `--measurement`, `--from`, `--to`, `--last` |

### scim-2-schemas

| Command | Flags |
|---|---|
| `get-group` | — |
| `get-user` | — |
| `get-group-id` | `--schema-id` *(required)* |

### send-activation-email

| Command | Flags |
|---|---|
| `get-bulk-resend-job-status` | `--job-id` *(required)* |
| `get-bulk-resend-job-errors` | `--job-id` *(required)*, `--max` |
| `initiate-bulk-resend-job` | — |

### service-apps

| Command | Flags |
|---|---|
| `create-access-token` | `--application-id` *(required)*, `--client-id`, `--client-secret`, `--target-org-id`, `--body`, `--body-file` |

### live-monitoring

| Command | Flags |
|---|---|
| `get-meeting-metrics-categorized-country` | `--site-ids`, `--site-url`, `--body`, `--body-file` |

### archive-users

| Command | Flags |
|---|---|
| `get` | `--useruuid` *(required)* |
| `query` | `--filter` |

<!-- codegen:end -->
