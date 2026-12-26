"""MCP Client + Vertex AI Gemini Research Agent with Structured Outputs & Cost Audit.

Architecture:
1. Launches `src/mcp_server.py` over real MCP `stdio` transport and discovers tools dynamically.
2. Runs a bounded Gemini tool-calling loop (`max_tool_rounds = 4`) with graceful fallback.
3. Enforces a Pydantic `ResearchBrief` structured output contract with citations,
   `catalyst_found`, `confidence`, and HITL `requires_human_review` flagging.
4. Captures full run observability (tool trace, token usage, latency_ms, estimated_cost_usd).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field

load_dotenv()

MODEL_NAME = os.environ.get("GEMINI_AGENT_MODEL", "gemini-3.5-flash")
VERTEX_LOCATION = os.environ.get("GCP_LLM_LOCATION", "global")
MCP_SERVER_SCRIPT = Path(__file__).resolve().parent / "mcp_server.py"
MAX_TOOL_ROUNDS = 4

# Approximate Gemini 2.5 Flash Vertex AI pricing (USD per 1M tokens) for cost observability
INPUT_COST_PER_1M = 0.15
OUTPUT_COST_PER_1M = 0.60

SYSTEM_INSTRUCTION = """You are a rigorous financial research analyst using governed MCP tools.

Strict rules:
1. NEVER invent prices, percentages, dates, news titles, or URLs. Every number and claim MUST come
   directly from tool outputs in this session.
2. Always note the exact `as_of_date` returned by the market tools.
3. Distinguish bullish catalysts from risks clearly when summarizing news.
4. If no clear fundamental news catalyst is returned, set `catalyst_found = false` and state so
   honestly—do NOT fabricate a reason for a price move.
5. If the user asks for an unmonitored ticker or a metric not provided by your tools (e.g., Sharpe
   ratio or 1-year max drawdown), state the limitation honestly, set `confidence <= 0.5`, and set
   `requires_human_review = true`.
"""


class Citation(BaseModel):
    title: str
    published_date: str
    url: str


class ResearchBrief(BaseModel):
    question: str
    as_of_date: str | None = Field(
        default=None, description="Latest market data date from tools (YYYY-MM-DD)."
    )
    answer_summary: str = Field(description="Concise, evidence-grounded answer.")
    key_metrics: list[str] = Field(
        default_factory=list, description="Exact numeric facts directly from tool outputs."
    )
    catalyst_found: bool = Field(
        description="True only if retrieved news explicitly supports a catalyst."
    )
    citations: list[Citation] = Field(
        default_factory=list, description="Exact articles cited from search_stock_news."
    )
    confidence: float = Field(ge=0.0, le=1.0)
    requires_human_review: bool = Field(
        description="True if confidence < 0.7, data is missing, or action needs human sign-off."
    )
    limitations: str | None = Field(
        default=None, description="Any missing metrics, unmonitored tickers, or tool limits."
    )


class ToolCallTrace(BaseModel):
    round_num: int
    tool_name: str
    arguments: dict[str, Any]
    latency_ms: int
    is_error: bool


class AgentAudit(BaseModel):
    model: str
    tool_rounds: int
    tool_traces: list[ToolCallTrace]
    input_tokens: int
    output_tokens: int
    latency_ms: int
    estimated_cost_usd: float
    hit_round_cap: bool


class AgentRunResult(BaseModel):
    brief: ResearchBrief
    audit: AgentAudit


def _clean_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip JSON Schema keys not accepted by Vertex AI FunctionDeclaration."""
    allowed_keys = {
        "type",
        "description",
        "properties",
        "required",
        "items",
        "enum",
        "minimum",
        "maximum",
        "minLength",
        "maxLength",
    }
    cleaned: dict[str, Any] = {}
    for k, v in schema.items():
        if k not in allowed_keys:
            continue
        if k == "properties" and isinstance(v, dict):
            cleaned[k] = {pk: _clean_json_schema(pv) for pk, pv in v.items()}
        elif k == "items" and isinstance(v, dict):
            cleaned[k] = _clean_json_schema(v)
        else:
            cleaned[k] = v
    return cleaned


def _mcp_tools_to_gemini_tool(mcp_tools: list[Any]) -> types.Tool:
    declarations: list[types.FunctionDeclaration] = []
    for t in mcp_tools:
        params = _clean_json_schema(t.input_schema or {"type": "object", "properties": {}})
        declarations.append(
            types.FunctionDeclaration(
                name=t.name,
                description=t.description or "",
                parameters_json_schema=params,
            )
        )
    return types.Tool(function_declarations=declarations)


async def ask_research_agent(
    question: str,
    max_tool_rounds: int = MAX_TOOL_ROUNDS,
    model: str = MODEL_NAME,
) -> AgentRunResult:
    project_id = os.environ.get("GCP_PROJECT_ID")
    if not project_id:
        raise RuntimeError("Missing GCP_PROJECT_ID environment variable (set it in .env).")

    genai_client = genai.Client(vertexai=True, project=project_id, location=VERTEX_LOCATION)
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER_SCRIPT)],
        env=os.environ.copy(),
    )

    started = time.monotonic()
    total_in_tokens = 0
    total_out_tokens = 0
    tool_traces: list[ToolCallTrace] = []
    hit_round_cap = False
    rounds_used = 0

    async with (
        stdio_client(server_params) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        listed = await session.list_tools()
        gemini_tool = _mcp_tools_to_gemini_tool(listed.tools)

        contents: list[types.Content] = [
            types.Content(role="user", parts=[types.Part.from_text(text=question)])
        ]

        # Phase 1: Bounded agentic tool-calling loop over real MCP stdio
        for round_num in range(1, max_tool_rounds + 1):
            resp = await genai_client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    tools=[gemini_tool],
                    temperature=0.1,
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                ),
            )
            if resp.usage_metadata:
                total_in_tokens += resp.usage_metadata.prompt_token_count or 0
                total_out_tokens += resp.usage_metadata.candidates_token_count or 0

            model_content = resp.candidates[0].content if resp.candidates else None
            if model_content is not None:
                contents.append(model_content)

            fn_calls = resp.function_calls or []
            if not fn_calls:
                break

            rounds_used = round_num
            response_parts: list[types.Part] = []

            for call in fn_calls:
                tool_name = call.name or ""
                tool_args = dict(call.args) if call.args else {}
                t0 = time.monotonic()
                tool_res = await session.call_tool(tool_name, arguments=tool_args)
                dt_ms = int((time.monotonic() - t0) * 1000)

                raw_text = "\n".join(
                    block.text for block in tool_res.content if getattr(block, "text", None)
                )
                try:
                    payload: dict[str, Any] = json.loads(raw_text)
                except json.JSONDecodeError:
                    payload = {"result": raw_text}

                is_err = bool(getattr(tool_res, "is_error", False)) or ("error" in payload)
                tool_traces.append(
                    ToolCallTrace(
                        round_num=round_num,
                        tool_name=tool_name,
                        arguments=tool_args,
                        latency_ms=dt_ms,
                        is_error=is_err,
                    )
                )
                response_parts.append(
                    types.Part.from_function_response(name=tool_name, response=payload)
                )

            contents.append(types.Content(role="user", parts=response_parts))
            if round_num == max_tool_rounds:
                hit_round_cap = True

        # Phase 2: Enforce Pydantic Structured Output synthesis (graceful fallback if cap hit)
        synthesis_prompt = (
            "Now synthesize your final answer into the required JSON schema strictly from the "
            "tool outputs gathered above."
        )
        if hit_round_cap:
            synthesis_prompt += (
                " Note: tool round cap was reached; summarize only verified facts gathered so far, "
                "lower confidence accordingly, and set requires_human_review=true."
            )
        contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=synthesis_prompt)])
        )

        final_resp = await genai_client.aio.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=ResearchBrief,
                temperature=0.0,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        if final_resp.usage_metadata:
            total_in_tokens += final_resp.usage_metadata.prompt_token_count or 0
            total_out_tokens += final_resp.usage_metadata.candidates_token_count or 0

        brief = ResearchBrief.model_validate_json(final_resp.text or "{}")

        # Programmatic HITL guardrail enforcement (never rely solely on prompt compliance!)
        if brief.confidence < 0.70 or hit_round_cap:
            brief.requires_human_review = True

    total_ms = int((time.monotonic() - started) * 1000)
    est_cost = (total_in_tokens / 1_000_000) * INPUT_COST_PER_1M + (
        total_out_tokens / 1_000_000
    ) * OUTPUT_COST_PER_1M

    audit = AgentAudit(
        model=model,
        tool_rounds=rounds_used,
        tool_traces=tool_traces,
        input_tokens=total_in_tokens,
        output_tokens=total_out_tokens,
        latency_ms=total_ms,
        estimated_cost_usd=round(est_cost, 6),
        hit_round_cap=hit_round_cap,
    )
    return AgentRunResult(brief=brief, audit=audit)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the Pulse Radar MCP Research Agent.")
    parser.add_argument("question", type=str, help="Natural language research question.")
    args = parser.parse_args()

    result = asyncio.run(ask_research_agent(args.question))
    print("\n=== Structured ResearchBrief ===")
    print(json.dumps(result.brief.model_dump(), indent=2, ensure_ascii=False))
    print("\n=== Observability & Cost Audit ===")
    print(json.dumps(result.audit.model_dump(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
