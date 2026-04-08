"""
FastMCP server that bridges LLM tool calls to the Microsoft Fabric Data Agent API.

Architecture:
    OpenClaw → LLM → [MCP tool call] → this server → Fabric Data Agent API → response
"""

import base64
import logging
import os
import re
import tempfile
import time
import uuid

import plotly.graph_objects as go
import openai
from fastmcp import FastMCP

from auth import get_token
from config import settings

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

RUN_POLL_TIMEOUT = 120  # seconds

mcp = FastMCP("Fabric Data Agent")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_assistant_id: str | None = None


def _get_client() -> openai.OpenAI:
    """Create an OpenAI client with a fresh Fabric bearer token.

    The bearer token expires regularly, so building a client per request keeps
    long-running OpenClaw sessions working without requiring a restart.
    """
    token = get_token()
    base_url = (
        f"https://api.fabric.microsoft.com/v1/workspaces/{settings.FABRIC_WORKSPACE_ID}"
        f"/dataagents/{settings.FABRIC_AGENT_ID}/aiassistant/openai"
    )
    logger.info("OpenAI client created for Fabric Data Agent")
    return openai.OpenAI(
        base_url=base_url,
        api_key=token,
        default_headers={"Authorization": f"Bearer {token}"},
        default_query={"api-version": settings.FABRIC_API_VERSION},
    )


def _ensure_assistant(client: openai.OpenAI) -> str:
    """Create (or reuse) the Fabric assistant object."""
    global _assistant_id
    if _assistant_id is None:
        assistant = client.beta.assistants.create(model="not used")
        _assistant_id = assistant.id
        logger.info("Created Fabric assistant: %s", _assistant_id)
    return _assistant_id


def _warmup():
    """Pre-authenticate and create assistant so first tool call is fast."""
    try:
        client = _get_client()
        _ensure_assistant(client)
        logger.info("Warmup complete — client and assistant ready")
    except Exception as exc:
        logger.warning("Warmup failed (will retry on first call): %s", exc)


def _extract_sql_from_run(client: openai.OpenAI, thread_id: str, run_id: str) -> str | None:
    """Walk run steps and return the first SQL query found in tool-call outputs."""
    try:
        steps = client.beta.threads.runs.steps.list(thread_id=thread_id, run_id=run_id)
        for step in steps.data:
            if step.type == "tool_calls" and step.step_details:
                for tool_call in step.step_details.tool_calls:
                    output = getattr(tool_call, "output", None) or ""
                    if not output and hasattr(tool_call, "function"):
                        output = getattr(tool_call.function, "output", "") or ""
                    if output and any(kw in output.upper() for kw in ("SELECT", "FROM", "WHERE")):
                        return output.strip()
    except Exception as exc:
        logger.warning("Could not extract SQL from run steps: %s", exc)
    return None


def _query_fabric(question: str) -> dict:
    """Send a question to the Fabric Data Agent and return parsed results.

    Returns a dict with keys: answer, sql (optional).
    """
    client = _get_client()
    assistant_id = _ensure_assistant(client)

    thread = client.beta.threads.create()
    client.beta.threads.messages.create(
        thread_id=thread.id,
        role="user",
        content=question,
    )

    run = client.beta.threads.runs.create(
        thread_id=thread.id,
        assistant_id=assistant_id,
    )
    logger.info("Run created: %s (status=%s)", run.id, run.status)

    poll_interval = 2
    start = time.time()
    while time.time() - start < RUN_POLL_TIMEOUT:
        run = client.beta.threads.runs.retrieve(thread_id=thread.id, run_id=run.id)
        if run.status in ("completed", "failed", "cancelled", "expired"):
            break
        time.sleep(poll_interval)
        poll_interval = min(poll_interval + 0.5, 5)

    if run.status == "failed":
        error_msg = getattr(run, "last_error", None) or "unknown error"
        raise RuntimeError(f"Fabric Data Agent run failed: {error_msg}")
    elif run.status == "expired":
        raise RuntimeError(
            "Fabric Data Agent run timed out. Try a simpler question or increase timeout."
        )
    elif run.status != "completed":
        raise RuntimeError(
            f"Fabric Data Agent run did not complete. Status: {run.status}"
        )

    messages = client.beta.threads.messages.list(
        thread_id=thread.id, order="asc"
    )

    # Collect assistant reply text blocks (ordered oldest → newest)
    answer_parts: list[str] = []
    for msg in messages.data:
        if msg.role == "assistant":
            for block in msg.content:
                if hasattr(block, "text"):
                    answer_parts.append(block.text.value)

    answer_text = "\n".join(answer_parts) if answer_parts else "(no answer returned)"
    sql_query = _extract_sql_from_run(client, thread.id, run.id)

    return {"answer": answer_text, "sql": sql_query}


# ---------------------------------------------------------------------------
# Chart helpers
# ---------------------------------------------------------------------------

def _parse_table_data(text: str) -> tuple[list[str], list[float]] | None:
    """Best-effort extraction of label→value pairs from Fabric response text.

    Handles:
    - Markdown-style table rows:  | Label | 123 |
    - Bullet / dash lines:        - Label: 123
    - Simple "Label  123" columns
    """
    labels: list[str] = []
    values: list[float] = []

    # Strategy 1: markdown table rows (skip header separators)
    md_rows = re.findall(r"\|([^|]+)\|([^|]+)\|", text)
    for lbl, val in md_rows:
        lbl = lbl.strip()
        val = val.strip().replace(",", "").replace("$", "")
        if re.fullmatch(r"-+", lbl) or re.fullmatch(r"-+", val):
            continue  # separator line
        try:
            values.append(float(val))
            labels.append(lbl)
        except ValueError:
            continue
    if labels:
        return labels, values

    # Strategy 2: bullet / colon lines  ("- Label: 123" or "* Label: 123")
    bullet_pairs = re.findall(r"[-*•]\s*(.+?):\s*([\d,.$]+)", text)
    for lbl, val in bullet_pairs:
        val_clean = val.strip().replace(",", "").replace("$", "")
        try:
            values.append(float(val_clean))
            labels.append(lbl.strip())
        except ValueError:
            continue
    if labels:
        return labels, values

    # Strategy 3: two-column whitespace-separated lines
    col_pairs = re.findall(r"^(.+?)\s{2,}([\d,.$]+)\s*$", text, re.MULTILINE)
    for lbl, val in col_pairs:
        val_clean = val.strip().replace(",", "").replace("$", "")
        try:
            values.append(float(val_clean))
            labels.append(lbl.strip())
        except ValueError:
            continue
    if labels:
        return labels, values

    return None


def _generate_chart(
    title: str,
    labels: list[str],
    values: list[float],
    chart_type: str = "bar",
) -> str:
    """Render a chart with Plotly and return the path to the saved PNG file."""
    colors = "#0078d4"

    if chart_type == "pie":
        fig = go.Figure(
            data=[go.Pie(labels=labels, values=values, textinfo="label+percent")]
        )
    elif chart_type == "hbar":
        fig = go.Figure(
            data=[go.Bar(x=values, y=labels, orientation="h", marker_color=colors)]
        )
    elif chart_type == "line":
        fig = go.Figure(
            data=[go.Scatter(x=labels, y=values, mode="lines+markers", marker_color=colors)]
        )
    else:  # default: bar
        fig = go.Figure(
            data=[go.Bar(x=labels, y=values, marker_color=colors)]
        )

    fig.update_layout(
        title=title,
        template="plotly_white",
        width=1000,
        height=600,
        margin=dict(l=60, r=40, t=60, b=60),
    )

    chart_dir = tempfile.gettempdir()
    chart_path = os.path.join(chart_dir, f"fabric_chart_{uuid.uuid4().hex[:8]}.png")
    fig.write_image(chart_path, scale=2)
    return chart_path


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------

@mcp.tool()
def ask_fabric(question: str) -> str:
    """Query the Microsoft Fabric Data Agent with a natural-language question.

    Returns the agent's answer and, when available, the SQL query it executed.
    """
    try:
        result = _query_fabric(question)
    except Exception as exc:
        logger.exception("ask_fabric failed")
        return f"❌ Error querying Fabric Data Agent: {exc}"

    parts = [result["answer"]]
    if result.get("sql"):
        parts.append(f"\n📊 SQL Query:\n```sql\n{result['sql']}\n```")
    return "\n".join(parts)


@mcp.tool()
def visualize_fabric(question: str, chart_type: str = "bar") -> list:
    """Query the Fabric Data Agent and generate a chart from the results.

    Supported chart_type values: bar, line, pie, hbar.
    Returns the answer text and the chart image.
    """
    try:
        result = _query_fabric(question)
    except Exception as exc:
        logger.exception("visualize_fabric failed")
        return f"❌ Error querying Fabric Data Agent: {exc}"

    answer = result["answer"]
    parsed = _parse_table_data(answer)

    if parsed is None:
        return (
            f"{answer}\n\n"
            "⚠️ Could not extract tabular data from the response to generate a chart."
        )

    labels, values = parsed

    try:
        chart_path = _generate_chart(
            title=question,
            labels=labels,
            values=values,
            chart_type=chart_type,
        )
    except Exception as exc:
        logger.exception("Chart generation failed")
        return f"{answer}\n\n⚠️ Chart generation failed: {exc}"

    # Read chart as base64 for MCP image content
    from mcp.types import ImageContent, TextContent

    with open(chart_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    parts = [answer]
    if result.get("sql"):
        parts.append(f"\n📊 SQL Query:\n```sql\n{result['sql']}\n```")

    return [
        TextContent(type="text", text="\n".join(parts)),
        ImageContent(type="image", data=image_b64, mimeType="image/png"),
    ]


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    settings.validate()
    logger.info("Starting Fabric Data Agent MCP server")
    mcp.run()
