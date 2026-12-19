---
name: webex-cli
description: "Webex CLI: query and manage Webex Admin, Calling, Contact Center, Devices, Meetings, and Messaging APIs via the `webex` command-line tool. Use for listing resources, checking configurations, debugging API calls, and administering Webex environments."
argument-hint: "[command or resource-name]"
allowed-tools: Bash, Read, Grep, Glob
user-invocable: true
---

# Webex CLI Skill

This skill uses the `webex` CLI tool to interact with Webex APIs — Admin, Calling, Contact Center, Devices, Meetings, and Messaging.

**Setup:** Install the CLI via `curl -fsSL https://raw.githubusercontent.com/Cloverhound/webex-cli/main/install.sh | sh`, or set the path to your local build below.

**Binary path** (update to match your installation):
```bash
webex
```

## Authentication

The CLI supports OAuth login with tokens stored in the OS keyring, or in a credentials file when no keyring is available.

```bash
webex auth status                        # Show current user, org, token expiry
webex auth list                          # List all stored users
webex auth token --output json           # Access token with its expiry, user, and org
webex auth token --min-ttl 30m           # Refresh first if under 30 minutes remain
webex auth switch <email>                # Change default user
webex auth set-folder-default <email>    # Set default user for current folder
webex auth clear-folder-default          # Remove folder default
webex auth set-org <orgId>               # Set a persistent org override (partner admins)
webex auth clear-org                     # Clear the org override
webex login                              # OAuth login (opens browser, or device login when headless)
webex login --device --output json       # Device login; prints the URL and code as JSON
webex logout [email]                     # Remove stored credentials
```

If not logged in, use `--token <TOKEN>` or set `$WEBEX_TOKEN` or `$WEBEX_REFRESH_TOKEN`.

**Logging in from an agent:** In a sandbox, over SSH, or wherever no browser can reach the CLI, run `webex login --device --output json` in the background. Its first JSON line has `verification_uri` and `user_code`, and the same text appears on stderr as `Open <url> and enter <code>`. Relay that line to the user word for word, and tell them the code expires in about 5 minutes. The user approves in their own browser. The command exits after approval and prints a second JSON line with `"status":"logged_in"`.

**Per-folder defaults:** Different folders can be associated with different Webex users via `auth set-folder-default`. When a folder default is set, that user's credentials are used automatically when running commands from that directory. This is useful when different project folders connect to different Webex orgs.

Token resolution order: `--token` flag > `WEBEX_TOKEN` env var > `WEBEX_REFRESH_TOKEN` env var > `--user` flag > `WEBEX_USER` env var > folder default (`.webex-cli/config.json`) > global default > stored login.

Org resolution order: `--organization` flag > `auth set-org` override > login user's home org.

**Read-only mode:** When `webex auth status` shows `Mode: read-only`, the stored login has read scopes only. Write requests fail with `read-only mode`, `--token`/`$WEBEX_TOKEN`/`$WEBEX_REFRESH_TOKEN` are refused, and only users marked `(read-only)` in `webex auth list` can be used. Do not try to leave read-only mode or work around it; tell the user which change you need and let them decide. Leaving it requires the user to run `webex login` in an interactive terminal.

## Command Structure

```
webex admin <resource> <action> [flags]      # Admin APIs (people, orgs, licenses, roles)
webex calling <resource> <action> [flags]    # Webex Calling APIs
webex cc <resource> <action> [flags]         # Contact Center APIs
webex device <resource> <action> [flags]     # Device APIs (devices, workspaces, xAPI)
webex meetings <resource> <action> [flags]   # Meetings APIs (scheduling, recordings)
webex messaging <resource> <action> [flags]  # Messaging APIs (rooms, messages, teams)
```

Aliases: `devices` for `device`, `meeting` for `meetings`, `msg` for `messaging`, `contact-center` for `cc`.

### Global Flags
- `--token <token>` — Override authentication
- `--user <email>` — Use a specific authenticated user
- `--organization <orgId>` — Override org ID for this command
- `--output json|table|csv|raw` — Output format (default: json)
- `--debug` — Show HTTP request/response details
- `--paginate` — Return every item in a list, reading all its pages; fails with `incomplete list` rather than return part of a list
- `--dry-run` — Print write requests (POST/PUT/DELETE/PATCH) without executing them; read operations still run normally
- `--region us|ca|eu|eun|in|au` — Data region for region-specific hosts, used by `calling reports-detailed-call-history` (default: `us`). Also settable with `webex config set region <region>` or `WEBEX_REGION`. A `451` error means the org's data lives in another region — the error names the correct one.
- `--cc-region us1|eu1|eu2|anz1|ca1|jp1|sg1|in1` — Contact Center data center for `cc` commands, including AI Agent Studio. Order: `--cc-region`, `WEBEX_CC_REGION`, then the region saved for the organization. With none of these, the first `cc` command finds the data center, saves it for the organization and says so on stderr; if no data center answers, it uses `us1` and saves nothing. A person can set it in a terminal with `webex config set cc-region <region>` (add `--organization <id>` for another org); the flag alone saves nothing. The MCP server does not run `config set`: pass `cc-region` in `flags` instead.

## Contact Center `--orgid` Handling

CC commands require `--orgid` (a per-command flag). **This is auto-populated from the logged-in user's org**, so you typically don't need to pass it manually.

The CLI auto-decodes base64-encoded Webex org IDs to UUID format. Both of these work:
```bash
webex cc site list                                    # Auto-populated from login
webex cc site list --orgid="4ebc486d-ff5f-..."        # Explicit UUID
webex cc site list --orgid="Y2lzY29zcGFyazovL3Vz..."  # Base64 — auto-decoded
```

If you need to override the org, use `--organization <orgId>` (global flag) which feeds into `--orgid` automatically. Both base64 and UUID formats are accepted.

## OrgID Format Troubleshooting

**General rule:** CC commands (`webex cc ...`) use UUID format; all other commands (`webex admin`, `webex calling`, etc.) use base64 format. The CLI normalizes automatically, but if an API call returns a 400 or 404 with an org-related error, the format passed may be wrong for that endpoint.

**If you get an org ID error, try the other format:**
```bash
# Got a 400 on a CC command? Make sure the value decodes to a plain UUID:
webex cc site list --orgid="4ebc486d-ff5f-4abc-9d44-1234567890ab"   # UUID
# Got a 400 on an admin/calling command? Make sure it's base64:
webex admin people list --organization="Y2lzY29zcGFyazovL3Vz..."    # Base64
```

You can inspect what the CLI resolved to by running `webex auth status` — the org ID shown there is the base64 form. The CLI sends base64 org IDs unpadded, as Webex issues them, whether you pass a UUID or a padded or unpadded base64 ID. Swap formats if calls are failing with 400/404 on org-scoped endpoints.

## CC Subcommand Names

Most CC resources use a consistent `list` subcommand. A few exceptions remain:

| Resource | List command | Notes |
|---|---|---|
| `dial-number` | `list-dialed-mapping` | Exception — descriptive name |
| `agents` | (none) | Agent operations: login, logout, state-change, etc. |
| `flow` | `list` | Draft authoring, current-format import/export, explicit legacy commands |

All other CC resources (site, team, users, global-variables, business-hour, audio-files, work-types, etc.) use `list`.

**Always check `--help` first** if a command fails with "unknown command".

## Shell Usage Best Practices

1. **Always redirect stderr separately** when capturing JSON output:
   ```bash
   # Mac/Linux/WSL — $TMPDIR is set on macOS; falls back to /tmp on Linux
   webex cc site list --orgid="$ORG" > "${TMPDIR:-/tmp}/result.json" 2>"${TMPDIR:-/tmp}/error.log"
   # Windows PowerShell
   # webex cc site list --orgid="$ORG" > "$env:TEMP\result.json" 2> "$env:TEMP\error.log"
   ```

2. **Use `--orgid=VALUE` syntax** (with `=`) for CC commands to avoid shell quoting issues. Do NOT use `--orgid "$VAR"` with a space — use `--orgid="$VAR"`.

3. **Write output to temp files first**, then read/analyze. Do NOT pipe webex output directly into python or jq in a single shell command — complex pipes can cause issues with the binary output.
   - Mac/Linux/WSL: use `"${TMPDIR:-/tmp}/filename.json"`
   - Windows PowerShell: use `"$env:TEMP\filename.json"`

4. **Check `--help` before guessing** subcommand names:
   ```bash
   webex <api> <resource> --help
   ```

## Using as an MCP Server

The CLI includes a built-in MCP server exposing four tools:

| Tool | API methods | When to use |
|---|---|---|
| `webex_read` | GET | List, get, download, export — auto-approvable |
| `webex_write` | POST / PUT / PATCH / DELETE | Create, update, delete — prompts for confirmation |
| `webex_help` | — | Discover commands and flags |
| `webex_usage` | — | View recent MCP command history |

In read-only mode the server does not register `webex_write`.

**Claude Code / stdio clients** — no server process needed:
```bash
claude mcp add webex -- webex mcp serve
```

**Claude Desktop / HTTP clients** — start the server first, then point the config at it:
```bash
# Start server (loopback only, port 47890)
webex mcp serve --http
```
Add to your Claude Desktop config file, then restart Claude Desktop:

| Platform | Config path |
|---|---|
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Linux | `~/.config/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |

```json
{
  "mcpServers": {
    "webex": { "url": "http://localhost:47890/mcp" }
  }
}
```
Use `--http-addr 127.0.0.1:<port>` to change the port.
Only loopback addresses (127.x.x.x / ::1) are accepted — the server cannot bind to public interfaces.

## Sub-Skills

For detailed flags, body schemas, and usage examples, Read the sub-skill file before working in that area.

Sub-skills are installed alongside this file. Resolve the base path for your platform:

| Platform | Skills base path |
|---|---|
| macOS / Linux | `~/.claude/skills/webex-cli/` |
| Windows | `%USERPROFILE%\.claude\skills\webex-cli\` |

| Area | Sub-path |
|---|---|
| Admin | `admin/SKILL.md` |
| Calling | `calling/SKILL.md` |
| Contact Center | `cc/SKILL.md` |
| Devices | `device/SKILL.md` |
| Meetings | `meetings/SKILL.md` |
| Messaging | `messaging/SKILL.md` |

## Quick Reference

```bash
# Admin — people, orgs, licenses
webex admin people list --max 10
webex admin people get-my-own
webex admin licenses list
webex admin organizations list

# Calling — locations, devices, queues, recordings
webex calling locations list
webex calling devices list
webex calling call-queue list-customer-assist
webex calling converged-recordings list --last 720h
webex calling converged-recordings download --recording-id <id> --output call.mp3

# Contact Center — sites, queues, entry points, flows
webex cc site list
webex cc contact-service-queue list
webex cc entry-point list
webex cc flow export --flow-id <id> --version draft > flow.json
webex cc audio-files download --id <id> --output prompt.wav
webex cc audio-files upload --file prompt.wav --name "Main Greeting"

# Device — devices, workspaces, xAPI
webex device devices list
webex device workspaces list
webex device xapi execute-command --command-name "Standby.Deactivate" --body '{"deviceId":"<id>"}'

# Meetings — schedule, recordings, transcripts
webex meetings meetings list
webex meetings recordings list
webex meetings recordings download --recording-id <id> --output meeting.mp4 --type recording
webex meetings recordings download --recording-id <id> --output meeting.vtt --type transcript
webex meetings transcripts list-meeting

# Messaging — see sub-skill for full reference
webex messaging rooms list --type group --last 24h
webex messaging messages list --room-id <roomId>
webex messaging messages create --body '{"roomId":"<roomId>","text":"Hello!"}'
# Local file upload via the existing files array (see Messaging sub-skill)
webex messaging messages create --body '{"toPersonEmail":"user@example.com","files":["./guide.md"]}'
```

## Flow authoring and migration

Current flow commands use the unprefixed Contact Center routes. `flow` is the canonical group; `flows` is an alias. Import/export now use the typed FlowV2 JSON contract, not legacy FDL. Existing automation consuming raw FDL must use `export-legacy` instead.

```bash
webex cc flow list
webex cc flow get --flow-id <id>
webex cc flow export --flow-id <id> --version draft > flow.json
webex cc flow validate --body-file flow.json
webex cc flow import --body-file flow.json --overwrite false --flow-type FLOW
webex cc flow patch-draft --flow-id <id> --body-file patch.json
webex cc flow export-legacy --flow-id <id> > legacy-flow.json
webex cc activities list-definitions
webex cc events list-specifications
webex cc templates list-flow
```

Bodies must be supplied with `--body` or `--body-file`; these generated commands do not read stdin. The CLI uses the fixed project ID internally. `--organization` overrides the login organization.

Current flow, activity, and event commands use unprefixed routes. Template discovery uses `/templates`. Legacy flow import/export retain their separate FDL contract.

**Imports from a file:** `flow import-legacy` and `functions import` upload the file that `--file` names, as `flow export-legacy` and `functions export` write it. The name comes from the file, so change it there to import a copy.

```bash
webex cc flow import-legacy --file legacy-flow.json --flow-type FLOW --overwrite no
webex cc functions import --file function.json --overwrite false
```


## Filtering and Pagination

CC list endpoints support RSQL filtering:
```bash
webex cc site list --filter='name=="Site A"'
webex cc team list --search="Sales"
```

Use `--paginate` to get every item in a list:
```bash
webex cc entry-point list --paginate
webex admin people list --paginate
webex meetings recordings list --paginate
```

`--paginate` returns every item in a list as one JSON array, reading as many pages as it takes. It always reads the whole list, so paging flags such as `--max`, `--start` and `--page` are ignored with it. If it cannot read the whole list, it fails with `incomplete list` rather than return part of it.

Details:
- Each list is read the way its API pages. Webex lists follow `Link: rel="next"` headers. Contact Center lists are read to their page count, and SCIM and AI Agent Studio lists to their stated total. Lists that return everything in one response are read once.
- It asks for 100 items per page, or fewer where an API allows fewer. The paging flags it ignores are `--page`, `--page-size`, `--size`, `--start`, `--start-index`, `--offset`, `--max`, `--count` and `--limit`.
- It fails on an error on a later page, a missing page count or total, a page that repeats, a list that ends before its total, or a next page on another host.
- Commands that return a single object ignore it. So do `cc tasks get`, `cc call-monitor list-sessions`, `calling emergency-services get-org-compliance-status-location-status-list` and the Slido `list-compliance-events` commands, whose paging is not known.

Or paginate manually (CC):
```bash
webex cc entry-point list --page=0 --page-size=100
webex cc entry-point list --page=1 --page-size=100
```

Or read one page at a time in Calling, which takes a zero-based `--start`:
```bash
webex calling hunt-group list --max=100 --start=0
webex calling hunt-group list --max=100 --start=100
```

Most other Webex lists (Admin, Device, Meetings, Messaging) take no start parameter. They page by a link in the `Link` response header, which only `--paginate` follows. Without it, `--max` sets the size of the first page and the command returns only that page.

## Output Handling

```bash
# Pretty JSON (default)
webex admin people list

# Table format
webex admin people list --output=table

# Raw JSON (no formatting)
webex admin people list --output=raw

# Save to file for processing (Mac/Linux/WSL)
webex admin people list > "${TMPDIR:-/tmp}/people.json"
```

## Converged Recordings: Admin vs Non-Admin Endpoints

The converged recordings API has two list endpoints with different access:

- **`list`** (`GET /convergedRecordings`) — Returns only the calling user's own recordings.
- **`list-admin-compliance-officer`** (`GET /admin/convergedRecordings`) — Returns recordings across the entire org. Requires `spark-admin:recordings_read` scope. Max 30-day time range.

The single-recording GET (`GET /convergedRecordings/{id}`) returns metadata for any recording the token can access. The `temporaryDirectDownloadLinks` field (needed for binary download) is included in the response only when the token has sufficient authorization — a user integration token may not receive download links for recordings owned by other users, while a service app token typically does.

```bash
# List recordings across the org (admin, max 30 days)
webex calling converged-recordings list-admin-compliance-officer --last 720h

# List only your own recordings
webex calling converged-recordings list --last 720h

# Download (requires temporaryDirectDownloadLinks in GET response)
webex calling converged-recordings download --recording-id <id> --output call.mp3
```

## When Answering Questions

1. **Check auth first** with `webex auth status` to confirm the user is logged in
2. **Use `--help`** on any command you're not sure about before running it
3. **Write to temp files** when gathering data, then read the files to analyze
4. **Use `--paginate`** for list commands when you need all results
