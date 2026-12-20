# AntLeads MCP Server

An MCP (Model Context Protocol) server that lets AI clients such as Claude Code,
Claude Desktop and Gemini CLI read and update the AntLeads lead base.

## Architecture

- **MCP server**: `apps/mcp/server.py` (official `mcp` Python SDK v2, `MCPServer`).
- **REST client / tools**: `apps/mcp/client.py`, `apps/mcp/service.py`.
- **Backend access**: the MCP server calls the AntLeads REST API using a scoped
  API key (`MCP_API_KEY` on the backend, `ANTLEADS_API_KEY` on the MCP server).
  The API key only authorizes `/api/v1/leads*`, `/api/v1/tasks*`,
  `/api/v1/funnel*` and `/api/v1/automation*`; admin/data/auth routes still
  require a logged-in user session.
- **Client authentication**: every HTTP request to `/mcp` requires
  `Authorization: Bearer <MCP_ACCESS_TOKEN>`.
- **Deployment**: a second container `antleads-mcp` using the same image, routed
  by Traefik on `https://<domain>/mcp`.

## Tools

| Tool | Description |
| --- | --- |
| `list_leads` | List leads with optional `search`, `stage`, `source`, `owner`, `limit`. |
| `get_lead` | Get a lead by ID with contact info and interactions. |
| `create_lead` | Create a lead (name, source, stage, score, value, owner, next action, contact fields, tags, notes). |
| `update_lead` | Update only provided fields; contact fields are merged into `contact_info`. |
| `add_lead_interaction` | Register an interaction (`call`, `email`, `whatsapp`, `linkedin`, `meeting`, `note`). |
| `get_lead_stats` | Aggregate stats by stage/source/priority, average score and pipeline value. |
| `list_lead_options` | Valid stages, sources, interaction types and field hints. |

Valid stages: `new`, `contacted`, `qualified`, `proposal`, `won`, `archived`
(`lost` merged into `archived`). Valid interaction types: `call`, `email`,
`whatsapp`, `linkedin`, `meeting`, `note`. Deleting leads is intentionally not
exposed through MCP yet.

## Environment variables

Backend service (`antleads`):

| Variable | Purpose |
| --- | --- |
| `MCP_API_KEY` | Static key accepted as `Authorization: Bearer ...` on scoped `/api/v1` routes. |

MCP service (`antleads-mcp`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANTLEADS_API_URL` | `http://127.0.0.1:8000` | Internal AntLeads API URL (`http://antleads:8000` in compose). |
| `ANTLEADS_API_KEY` | empty | Must match backend `MCP_API_KEY`. |
| `MCP_ACCESS_TOKEN` | empty | Bearer token clients must send to `/mcp`. Empty disables HTTP access. |
| `MCP_TRANSPORT` | `streamable-http` | `streamable-http` or `stdio`. |
| `MCP_HOST` | `0.0.0.0` | Listen host for HTTP transport. |
| `MCP_PORT` | `8001` | Listen port for HTTP transport. |

## Client configuration

Replace `TOKEN` with the `MCP_ACCESS_TOKEN` value.

### Claude Code

CLI:

```bash
claude mcp add --transport http antleads https://lead.uplay.com.br/mcp \
  --header "Authorization: Bearer TOKEN"
```

`.mcp.json` (project scope):

```json
{
  "mcpServers": {
    "antleads": {
      "type": "http",
      "url": "https://lead.uplay.com.br/mcp",
      "headers": {
        "Authorization": "Bearer TOKEN"
      }
    }
  }
}
```

### Claude Desktop

Remote MCP (Settings → Connectors → Add custom connector): URL
`https://lead.uplay.com.br/mcp`, authentication as a custom header
`Authorization: Bearer TOKEN`.

For local `claude_desktop_config.json` with `mcp-remote`:

```json
{
  "mcpServers": {
    "antleads": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://lead.uplay.com.br/mcp",
        "--header",
        "Authorization: Bearer TOKEN",
        "--no-oauth"
      ]
    }
  }
}
```

### Gemini CLI

`~/.gemini/settings.json` (or `.gemini/settings.json` in a project):

```json
{
  "mcpServers": {
    "antleads": {
      "httpUrl": "https://lead.uplay.com.br/mcp",
      "headers": {
        "Authorization": "Bearer TOKEN"
      },
      "timeout": 30000
    }
  }
}
```

`httpUrl` uses Streamable HTTP; `url` is for SSE.

### Local stdio transport

For a local Claude Desktop/Code process without exposing HTTP:

```json
{
  "mcpServers": {
    "antleads": {
      "command": "uv",
      "args": ["run", "--no-dev", "python", "-m", "apps.mcp.server"],
      "env": {
        "MCP_TRANSPORT": "stdio",
        "ANTLEADS_API_URL": "http://127.0.0.1:8000",
        "ANTLEADS_API_KEY": "BACKEND_MCP_API_KEY"
      }
    }
  }
}
```

## Manual test

```bash
# Unauthorized request should return 401
curl -i -X POST https://lead.uplay.com.br/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'

# Authorized initialize (save mcp-session-id response header)
curl -i -X POST https://lead.uplay.com.br/mcp \
  -H 'Authorization: Bearer TOKEN' \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'
```

Rotate `MCP_API_KEY` and `MCP_ACCESS_TOKEN` if they leak; update both containers
and client configs afterwards. Keep the tokens out of Git.
