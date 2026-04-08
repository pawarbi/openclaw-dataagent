# OpenClaw Fabric Data Agent for WhatsApp

Query a Microsoft Fabric Data Agent from WhatsApp. This repo uses OpenClaw as the gateway, OpenRouter for the model, and a small Python MCP server that forwards tool calls to the Fabric Data Agent API.

> [!WARNING]
> This project is **highly experimental** and should not be treated as production-ready. Test it in a **secure, isolated environment** first, ideally a container or other locked-down runtime, and use **non-production data** until you are comfortable with the behavior, logging, credentials handling, and WhatsApp/OpenClaw operational model.

```
WhatsApp -> OpenClaw -> LLM via OpenRouter -> Python MCP server -> Microsoft Fabric Data Agent
```

## Shareability

**Yes, this is shareable for someone else to reproduce, but only if you share the repo without your live credentials or local runtime state.**

| Safe to share | Do not share |
|---|---|
| `README.md`, `setup.ps1`, `requirements.txt`, `.env.example`, `openclaw.json`, Python source files | `.env`, a populated `~\.openclaw\openclaw.json`, `~\.openclaw\credentials\whatsapp\`, browser/account sign-in state, screenshots of QR codes |

If you plan to zip this folder and send it to someone, remove `.env` first or replace it with `.env.example`.

## What the other person needs

| Requirement | Notes |
|---|---|
| Windows machine | `setup.ps1` is Windows-oriented |
| Python 3.10+ | Required by the type syntax used in the code |
| Node.js 22.14+ | OpenClaw docs recommend Node 24 |
| Microsoft account with Fabric access | Must have access to the target Fabric workspace and Data Agent |
| OpenRouter API key | Their own key is recommended |
| WhatsApp account | Needed to link a device in OpenClaw |
| Local browser | Required for the first Microsoft sign-in |

## Quick start

```powershell
git clone <repo-url> openclaw-dataagent
cd openclaw-dataagent
.\setup.ps1
```

`setup.ps1` does the following:

1. Verifies Node.js, Python, and pip.
2. Installs `openclaw` globally with npm.
3. Installs Python dependencies from `requirements.txt`.
4. Copies `openclaw.json` to `~\.openclaw\openclaw.json` if it does not already exist.
5. Copies `.env.example` to `.env` if it does not already exist.

If you prefer to do the same manually:

```powershell
npm install -g openclaw@latest
pip install -r requirements.txt
copy .env.example .env
if (!(Test-Path "$HOME\.openclaw")) { New-Item -ItemType Directory -Path "$HOME\.openclaw" | Out-Null }
copy openclaw.json "$HOME\.openclaw\openclaw.json"
```

## Configuration

### 1. Fill in `.env`

Copy `.env.example` to `.env` and set the Fabric values:

```ini
FABRIC_WORKSPACE_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
FABRIC_AGENT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
# FABRIC_API_VERSION=2024-05-01-preview
# FABRIC_AI_SKILL_STAGE=production
```

| Variable | Required | Notes |
|---|---|---|
| `FABRIC_WORKSPACE_ID` | Yes | Fabric workspace GUID |
| `FABRIC_AGENT_ID` | Yes | Fabric Data Agent GUID |
| `FABRIC_API_VERSION` | No | Defaults to `2024-05-01-preview` |
| `FABRIC_AI_SKILL_STAGE` | No | Present in config, currently not used by the server code |

### 2. Update `~\.openclaw\openclaw.json`

The template in this repo must be edited before use.

```json
{
  "mcp": {
    "servers": {
      "fabric-data-agent": {
        "command": "python",
        "args": ["fabric_mcp_server.py"],
        "cwd": "C:\\path\\to\\openclaw-dataagent"
      }
    }
  },
  "channels": {
    "whatsapp": {
      "allowFrom": ["+1XXXXXXXXXX"]
    }
  },
  "agents": {
    "defaults": {
      "model": {
        "primary": "openrouter/anthropic/claude-haiku-4.5"
      }
    }
  },
  "env": {
    "OPENROUTER_API_KEY": "your-openrouter-api-key-here"
  }
}
```

Update these fields:

1. `mcp.servers.fabric-data-agent.cwd` -> absolute path to this repo on that machine
2. `channels.whatsapp.allowFrom` -> the WhatsApp number allowed to talk to the agent
3. `env.OPENROUTER_API_KEY` -> a real OpenRouter key
4. `agents.defaults.model.primary` -> optional; change if you want a different OpenRouter model

## First-time setup and run

Run the following after configuration:

```powershell
openclaw onboard
openclaw channels login
openclaw gateway start
```

Useful follow-up commands:

```powershell
openclaw channels status
openclaw dashboard
```

Then send a WhatsApp message such as:

```text
What were total sales last month?
Show monthly sales as a bar chart.
```

## Authentication

This repo does **not** require a custom Entra app registration.

The Python server uses `azure-identity` with `InteractiveBrowserCredential`:

1. On first use, a browser window opens and the user signs in with a Microsoft account that can access the Fabric workspace.
2. Tokens are stored in the OS-backed secure cache and refreshed automatically when possible.
3. If the cached refresh state becomes invalid or unused for too long, the user will need to sign in again.

This means each reproducing user needs their **own** Microsoft sign-in on their own machine.

## How the request flow works

1. A WhatsApp message reaches OpenClaw.
2. OpenClaw sends the conversation and available MCP tools to the configured model.
3. The model calls either `ask_fabric` or `visualize_fabric`.
4. `fabric_mcp_server.py` gets a Fabric bearer token and calls the Fabric Data Agent endpoint.
5. The response is returned to the model and then back to WhatsApp.

The current server targets this endpoint shape:

```text
https://api.fabric.microsoft.com/v1/workspaces/{workspace_id}/dataagents/{agent_id}/aiassistant/openai?api-version={api_version}
```

## Troubleshooting

| Problem | What to check |
|---|---|
| `Missing required configuration values` | `.env` is missing `FABRIC_WORKSPACE_ID` or `FABRIC_AGENT_ID` |
| Browser sign-in never appears | Run on a machine with a browser and desktop session |
| OpenClaw cannot start the MCP server | `cwd` in `~\.openclaw\openclaw.json` is wrong |
| WhatsApp login expired | Re-run `openclaw channels login` |
| Queries start failing later in a long session | Restart the gateway if OpenClaw itself is stale; the MCP server now refreshes Fabric tokens per request |
| Chart generation fails | Ensure the Fabric answer includes tabular values the parser can turn into label/value pairs |

## Project structure

```text
openclaw-dataagent/
|-- fabric_mcp_server.py
|-- auth.py
|-- config.py
|-- requirements.txt
|-- .env.example
|-- openclaw.json
|-- setup.ps1
|-- openclaw-fabric-whatsapp.md
`-- README.md
```

## Notes and limitations

- Treat this as an experimental integration, not a hardened production service.
- Prefer running it in a secure container or similarly isolated environment.
- Use non-production or sanitized data for early testing.
- This is designed for a delegated user sign-in flow, not service principal or managed identity auth.
- A reproducing user still needs their own Fabric access, OpenRouter key, and WhatsApp/device link.
- OpenClaw and the WhatsApp session need to stay running if you want the bot to be available continuously.

## References

- [OpenClaw docs](https://docs.openclaw.ai)
- [OpenRouter docs](https://openrouter.ai/docs)
- [Microsoft Fabric Data Agent docs](https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent)
