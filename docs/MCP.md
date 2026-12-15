# MCP (district events, motions, inquiries)

Klubtool exposes an MCP server at `/mcp/` so tools like Claude can list and manage **district events**, **motions (Anträge)**, and **inquiries (Anfragen)** with the same permissions as the web UI.

## 1. Create a token

1. Log in and open **Settings** (`/user/settings/`).
2. Under **MCP Access**, click **Create MCP token** (or **Reset MCP token**).
3. Copy the **MCP server URL** and **Bearer token** immediately — the raw token is shown only once.

## 2. Add in Claude

Use the **HTTPS** MCP server URL from Settings (for example `https://klub.neubauergruene.at/mcp/`) and the Bearer token.

### Claude (claude.ai and Claude Desktop)

1. Open **Customize → Connectors → Add custom connector**.
2. Paste the MCP server URL.
3. Under **Request headers**, add `Authorization`.
4. Set the value to `Bearer YOUR_TOKEN_HERE` (include the word `Bearer` and a space).
5. Click **Add**. In a chat, open **+ → Connectors** and enable the connector.

Team/Enterprise owners add the connector under **Organization settings → Connectors → Add → Custom** (choose **Web** if asked). Members then connect it under **Customize → Connectors**.

If the Request headers field is not available, use Claude Code or the Desktop config below.

### Claude Code

```bash
claude mcp add --transport http klubtool https://klub.neubauergruene.at/mcp/ \
  --header "Authorization: Bearer YOUR_TOKEN_HERE"
```

Or add `.mcp.json` in the project:

```json
{
  "mcpServers": {
    "klubtool": {
      "type": "http",
      "url": "https://klub.neubauergruene.at/mcp/",
      "headers": {
        "Authorization": "Bearer YOUR_TOKEN_HERE"
      }
    }
  }
}
```

### Claude Desktop config file

If you configure MCP via `claude_desktop_config.json` instead of Connectors, bridge the remote HTTPS server with `mcp-remote`:

```json
{
  "mcpServers": {
    "klubtool": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://klub.neubauergruene.at/mcp/",
        "--header",
        "Authorization:${AUTH_HEADER}"
      ],
      "env": {
        "AUTH_HEADER": "Bearer YOUR_TOKEN_HERE"
      }
    }
  }
}
```

Restart Claude Desktop after saving. Config locations: macOS `~/Library/Application Support/Claude/claude_desktop_config.json`, Windows `%APPDATA%\Claude\claude_desktop_config.json`.

For local development the app still listens on HTTP; Settings always shows `https://`. Use HTTPS in production, or `http://localhost/mcp/` (nginx) / `http://localhost:8000/mcp/` when talking to Django directly.

## 3. Available tools

| Tool | Description |
|------|-------------|
| `list_districts` | Districts you can access (`can_manage_events` flag) |
| `list_district_events` | Events for a district |
| `get_district_event` | Single event by id |
| `create_district_event` | Create event (district managers only) |
| `update_district_event` | Update event (managers only) |
| `delete_district_event` | Delete event (managers only) |
| `list_groups` | Groups you can access (`can_manage_events` flag) |
| `list_group_events` | Party events for a group |
| `get_group_event` | Single party event by id |
| `create_group_event` | Create party event (group managers only) |
| `update_group_event` | Update party event (managers or event creator) |
| `delete_group_event` | Delete party event (managers or event creator) |
| `list_motions` | Search/list motions with optional filters (view access) |
| `get_motion` | Single motion by id (view access) |
| `create_motion` | Create motion as draft (group members / `motion.create`) |
| `update_motion` | Update motion; optional `status_change` for committee assignment and votes (status-change permission); `get_motion` includes `status_history` |
| `list_inquiries` | Search/list inquiries with optional filters (view access) |
| `get_inquiry` | Single inquiry by id (view access) |
| `create_inquiry` | Create inquiry as draft (group members / `motion.create`) |
| `update_inquiry` | Update inquiry; omitted fields unchanged; status not editable |
| `update_motion_order` | Set `session_rank` for motions in a session (superuser or `session.view`) |
| `update_inquiry_order` | Set `session_rank` for inquiries in a session (superuser or `session.view`) |
| `upload_session_attachment` | Upload file to session (superuser only; max 50 MB) |
| `create_session_upload_url` | One-time PUT URL for session upload (10 min, max 25 MB; superuser only; no file content in the tool call) |
| `upload_motion_attachment` | Upload file to motion (superuser, `motion.attach`, or group member) |
| `upload_inquiry_attachment` | Upload file to inquiry (same permissions as motion attachments) |
| `upload_committee_meeting_attachment` | Upload file to committee meeting (superuser or qualifying group leader; max 50 MB) |
| `create_committee_meeting_upload_url` | One-time PUT URL for committee meeting upload (10 min, max 25 MB; no file content in the tool call) |
| `upload_group_meeting_attachment` | Upload file to group meeting (superuser or group manager; max 50 MB) |
| `create_group_meeting_upload_url` | One-time PUT URL for group meeting upload (10 min, max 25 MB; no file content in the tool call) |
| `update_group_meeting_attachment` | Update group meeting attachment metadata and optionally replace the file (superuser or group manager) |
| `list_group_meetings` | List group meetings for a group with optional date filters (group member view access) |
| `get_group_meeting` | Single group meeting by id (description, agenda/minute items, participants, attachments; view access) |
| `create_group_meeting` | Create group meeting (superuser or group manager; title auto-generated; status `scheduled`) |
| `update_group_meeting` | Update group meeting (superuser or group manager; omitted fields unchanged) |
| `list_committees` | List committees in a district (`id`, name, abbreviation) |
| `list_committee_meetings` | List committee meetings with optional committee and date filters |
| `list_sessions` | List council sessions in a district with optional date filters |
| `get_session` | Single council session by id (agenda, minutes, notes, attachments; view access) |
| `create_session` | Create council session (superuser only; title auto-generated) |
| `update_session` | Update council session (superuser only; omitted fields unchanged) |
| `get_committee_meeting` | Committee meeting details (agenda, minutes/Protokoll, participants, attachments, status) |
| `update_committee_meeting` | Update committee meeting (`title`, `location`, `agenda`, `minutes`/Protokoll); omitted fields unchanged; status not editable |
| `list_attachments` | List attachments for a session, motion, inquiry, committee meeting, district event, or group meeting |
| `delete_attachment` | Delete an attachment (same rules as web; confirm with user first) |

`get_motion` and `get_inquiry` include an `attachments` array (`id`, `filename`, `file_type`, `url`, `file_size`). Upload tools return the same attachment fields.

Example `create_district_event` arguments:

```json
{
  "district_id": 1,
  "title": "District assembly",
  "scheduled_date": "2026-09-15T18:00:00+02:00",
  "description": "Optional details",
  "external_link": "https://example.com"
}
```

Example `create_group_event` arguments:

```json
{
  "group_id": 1,
  "title": "Campaign stand",
  "scheduled_date": "2026-09-15T10:00:00+02:00",
  "location": "Main square",
  "invited_members_only": true,
  "invited_member_ids": [12, 15]
}
```

Managers and leaders always see every party event; `invited_member_ids` are `GroupMember` primary keys. Only group managers can set visibility fields on create.

Example `list_motions` arguments:

```json
{
  "search": "Wohnbau",
  "status": "draft",
  "session_id": 42,
  "party_id": 1,
  "motion_type": "general",
  "tags": ["housing"],
  "limit": 20,
  "offset": 0
}
```

Example `create_motion` arguments:

```json
{
  "title": "Motion title",
  "session_id": 42,
  "group_id": 3,
  "text": "Motion text",
  "rationale": "Why this motion",
  "motion_type": "general",
  "party_ids": [1],
  "tags": ["housing", "budget"]
}
```

`group_id` is optional when the user belongs to a group (defaults to the first accessible group). On create, motions are always saved as `draft` and do not accept `intervention_ids` (Wortmeldung); use `update_motion` with `intervention_ids` to set speakers after creation.

Example `update_motion` with committee referral and votes (requires status-change permission; same majority rules as the web UI):

```json
{
  "motion_id": 42,
  "status_change": {
    "status": "refer_to_committee",
    "committee_id": 3,
    "reason": "Budget review",
    "votes": [
      {"party_id": 1, "approve_votes": 8, "reject_votes": 2}
    ]
  }
}
```

Allowed `status_change.status` values: `refer_to_committee`, `voted_in_committee`, `approved`, `rejected`. Votes are required for those statuses; at least one party must cast approve or reject votes (no abstention). If referral votes do not show a majority in favor, the motion status becomes `refer_no_majority` and the committee is not assigned.

Example `update_motion_order` (requires `session.view` or superuser; inquiries use `update_inquiry_order` with `inquiry_orders` / `inquiry_id`):

```json
{
  "session_id": 42,
  "motion_orders": [
    {"motion_id": 10, "rank": 1},
    {"motion_id": 12, "rank": 2}
  ]
}
```

Items omitted from the list keep their current `session_rank`. Lower rank is shown first.

Example `upload_group_meeting_attachment` with `content_base64`:

```json
{
  "group_meeting_id": 15,
  "filename": "agenda.pdf",
  "content_base64": "<base64>",
  "file_type": "agenda",
  "description": "Agenda for Klubsitzung"
}
```

Example `update_group_meeting_attachment` (metadata only):

```json
{
  "attachment_id": 42,
  "file_type": "minutes",
  "description": "Revised protocol label"
}
```

Example `upload_motion_attachment` with `file_url` (preferred for large files; server downloads via HTTPS):

```json
{
  "motion_id": 42,
  "filename": "agenda.pdf",
  "file_url": "https://example.com/files/agenda.pdf",
  "file_type": "document",
  "description": "Supporting document"
}
```

Alternatively use `content_base64` (optional `data:` URL prefix is stripped) for small files.

Example `list_committee_meetings` arguments:

```json
{
  "district_id": 1,
  "committee_id": 3,
  "from_date": "2026-10-01",
  "to_date": "2026-10-31"
}
```

Example `update_committee_meeting` arguments:

```json
{
  "committee_meeting_id": 12,
  "title": "Kulturkommission 14.10.2026",
  "location": "Rathaus, Saal 2",
  "agenda": "TOP 1: Budget\nTOP 2: Berichte",
  "minutes": "Protokolltext. Weglassen lässt den bestehenden Text unverändert; \"\" löscht ihn."
}
```

Example `create_group_meeting` arguments (group manager or superuser):

```json
{
  "group_id": 5,
  "scheduled_date": "2026-09-15T18:00:00+02:00",
  "location": "Parteibüro",
  "description": "TOP 1: Strategie\nTOP 2: Wahlvorbereitung"
}
```

Example `update_group_meeting` arguments:

```json
{
  "group_meeting_id": 15,
  "location": "Parteibüro, Besprechungsraum",
  "description": "Aktualisierte Tagesordnung",
  "status": "invited"
}
```

Example `create_session` arguments (superuser only; status is always `scheduled`):

```json
{
  "district_id": 1,
  "scheduled_date": "2026-11-20T18:00:00+01:00",
  "session_type": "regular",
  "location": "Rathaus, Plenarsaal",
  "agenda": "TOP 1: Bürgerfragestunde"
}
```

Example `update_session` arguments:

```json
{
  "session_id": 42,
  "location": "Rathaus, Saal 2",
  "status": "invited",
  "committee_id": null
}
```

Allowed extensions: `.pdf`, `.doc`, `.docx`, `.txt`, `.jpg`, `.jpeg`, `.png`, `.gif`, `.xls`, `.xlsx`, `.ppt`, `.pptx`. Motion and inquiry uploads are limited to 10 MB; session and committee meeting uploads to 50 MB.

## Committee meeting upload URL (PUT)

1. Call `create_committee_meeting_upload_url` with `committee_meeting_id`, `filename`, and optional `file_type` / `description`.
2. `PUT` the raw file bytes to the returned `upload_url` within `expires_in` seconds (default 600). Each URL works once; max size 25 MB.
3. The response is JSON: `id`, `filename`, `file_size`.

**Deploy:** after upgrading, run once per environment:

```bash
docker compose exec app python manage.py createcachetable upload_token_cache
```

This creates the database table used for one-time upload tokens (`upload_tokens` cache alias).

**Claude sandbox:** for Claude to `PUT` files to your Klubtool host, add your production domain (for example `klub.neubauergruene.at`) to the **network allowlist** in Claude admin (sandbox / connector settings). MCP calls use `/mcp/`; the upload step uses `/uploads/attachments/…` on the same host.