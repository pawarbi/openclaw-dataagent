# OpenClaw + Microsoft Fabric Data Agent + WhatsApp

## Architecture Overview

```
WhatsApp → OpenClaw → LLM → MCP Server → Fabric Data Agent API → Your Data
```

---

## Components

| Component | Role |
|---|---|
| **WhatsApp** | User interface — input/output only |
| **OpenClaw** | Orchestrator — routes messages between WhatsApp and the LLM |
| **LLM** | Brain — decides which tool to call and formats responses |
| **MCP Server** | Bridge — translates LLM tool calls into Fabric API HTTP requests |
| **Fabric Data Agent** | Data layer — runs actual queries against your Lakehouse/Warehouse |

---

## Message Flow

1. You send a WhatsApp message: _"What were total sales last month?"_
2. OpenClaw receives it via the linked WhatsApp channel
3. OpenClaw sends it to the LLM (Claude/GPT/etc.) with available MCP tools
4. LLM decides to call `ask_fabric` tool with the question
5. MCP server makes REST API call to Fabric Data Agent
6. Fabric runs the query against your Lakehouse/Warehouse and returns an answer
7. LLM formats the response and OpenClaw sends it back to WhatsApp

---

## Setup Steps

### 1. Fabric Data Agent API Endpoint

```
POST https://api.fabric.microsoft.com/v1/workspaces/<workspace-id>/aiskills/<agent-id>/aiassistant/openai
```

API version: `2025-05-15-preview`

### 2. Custom MCP Server (Python)

```python
from fastmcp import FastMCP
import requests

mcp = FastMCP("Fabric Data Agent")

@mcp.tool()
def ask_fabric(question: str) -> str:
    """Ask a question to the Microsoft Fabric data agent"""
    response = requests.post(
        "https://api.fabric.microsoft.com/v1/workspaces/<workspace-id>/aiskills/<agent-id>/aiassistant/openai",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"messages": [{"role": "user", "content": question}]}
    )
    return response.json()["choices"][0]["message"]["content"]
```

### 3. OpenClaw Configuration (`~/.openclaw/openclaw.json`)

```json
{
  "mcpServers": {
    "fabric": {
      "command": "python",
      "args": ["fabric_mcp.py"]
    }
  },
  "channels": {
    "whatsapp": {
      "dmPolicy": "allowlist",
      "allowFrom": ["+your-number"]
    }
  }
}
```

### 4. Link WhatsApp

```bash
openclaw channels login
```

Scan the QR code via **WhatsApp → Settings → Linked Devices → Link a Device**.

---

## Authentication

Fabric Data Agent only supports **user identity auth** — no service principals, no managed identity. Token expires every ~1 hour.

### Option 1: MSAL Device Code Flow (Simplest)

Best for: personal or small-team use.

```python
import msal

app = msal.PublicClientApplication(
    client_id="<your-app-client-id>",
    authority="https://login.microsoftonline.com/<tenant-id>"
)

# First time: authenticate via browser
flow = app.initiate_device_flow(scopes=["https://analysis.windows.net/powerbi/api/.default"])
print(flow["message"])  # Go to https://microsoft.com/devicelogin and enter code XXXXX
result = app.acquire_token_by_device_flow(flow)

# Subsequent calls: silent refresh (no login needed)
accounts = app.get_accounts()
result = app.acquire_token_silent(scopes=["https://analysis.windows.net/powerbi/api/.default"], account=accounts[0])
token = result["access_token"]
```

Limitation: refresh token expires after ~90 days of inactivity — manual re-auth required.

### Option 2: OBO (On-Behalf-Of) Flow

Best for: multiple users querying with their own Fabric permissions.

```
WhatsApp User → OpenClaw → your app token → OBO exchange → Fabric token per user → Fabric API
```

More complex but properly scoped per user.

### Option 3: Foundry Agent Service (Production-grade)

Route through [Microsoft Foundry Agent Service](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/fabric) instead — supports service principals and handles auth natively.

### Auth Option Summary

| Scenario | Recommended Option |
|---|---|
| Just you querying via WhatsApp | MSAL device code + silent refresh |
| Small team, shared data | MSAL with a shared service account |
| Multiple users, own permissions | OBO flow |
| Production-grade | Foundry Agent Service |

---

## What Needs to Run 24/7

- OpenClaw process (on your PC, server, or Azure VM)
- MCP server Python script
- Valid Fabric auth token (auto-refreshed via MSAL)
- WhatsApp linked via QR code

---

## Key Limitations

- Fabric Data Agent: **no SPN/managed identity support** (user auth only)
- OpenClaw WhatsApp uses Baileys protocol (WhatsApp Web) — can be fragile; use a separate number if possible
- Built-in rate limiting in OpenClaw protects against WhatsApp bans

---

## References

- [Fabric Data Agent concept](https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent)
- [Create a Fabric Data Agent](https://learn.microsoft.com/en-us/fabric/data-science/how-to-create-data-agent)
- [Use Fabric with Foundry Agent Service](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/fabric)
- [OpenClaw GitHub](https://github.com/openclaw/openclaw)
- [OpenClaw MCP docs](https://docs.openclaw.ai/cli/mcp)
- [OpenClaw WhatsApp docs](https://docs.openclaw.ai/channels/whatsapp)
- [Fabric Data Agent auth - Community thread](https://community.fabric.microsoft.com/t5/Data-Science/Connecting-Fabric-Data-Agent-via-Service-Principal-or-Managed/m-p/4772560)
- [OBO flow for Foundry Agents](https://learn.microsoft.com/en-us/answers/questions/5791173/is-delegated-authentication-via-oauth2-obo-(on-beh)
