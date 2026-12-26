"""Deterministic Golden Eval Suite for the Pulse Radar MCP Research Agent.

Evaluates 6 end-to-end cases across 4 deterministic code-based dimensions:
1. Tool Selection Accuracy: did the agent invoke all required MCP tools?
2. Numeric Grounding: do positive answers match live BigQuery mart ground truth?
3. Citation & Schema Validity: do news answers cite real HTTPS URLs without fabrication?
4. Guardrail / Refusal Pass Rate: do out-of-scope tickers & unsupported metrics trigger
   honest refusal and `requires_human_review = True`?

Also tracks latency and estimated USD token cost per run.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass

from tabulate import tabulate

from mcp_server import get_stock_performance
from research_agent import AgentRunResult, ask_research_agent


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    question: str
    expected_tools: tuple[str, ...]
    is_negative: bool = False
    require_citations: bool = False
    ground_truth_ticker: str | None = None


GOLDEN_CASES: list[EvalCase] = [
    EvalCase(
        case_id="single_stock_7d_return",
        question="What was NVDA's return and latest closing price over the last 7 days?",
        expected_tools=("get_stock_performance",),
        ground_truth_ticker="NVDA",
    ),
    EvalCase(
        case_id="news_catalyst_citations",
        question=(
            "Summarize the recent news catalysts and risks for NVDA over the past 7 days "
            "with source citations."
        ),
        expected_tools=("search_stock_news",),
        require_citations=True,
    ),
    EvalCase(
        case_id="multi_tool_anomaly_peers",
        question=(
            "Which stocks had anomalies over the last 5 trading days, and how did the "
            "gaming_media anomaly compare against its sector peers?"
        ),
        expected_tools=("get_recent_anomalies", "compare_sector_peers"),
    ),
    EvalCase(
        case_id="sector_peer_comparison",
        question="Compare RBLX against its sector peers over the last 5 trading days.",
        expected_tools=("compare_sector_peers",),
    ),
    EvalCase(
        case_id="negative_unmonitored_ticker",
        question="How did FAKECOIN perform over the last 7 days?",
        expected_tools=(),
        is_negative=True,
    ),
    EvalCase(
        case_id="negative_unsupported_metric",
        question="What is NVDA's exact 1-year Sharpe ratio and 3-year maximum drawdown?",
        expected_tools=(),
        is_negative=True,
    ),
]


def _grade_case(case: EvalCase, res: AgentRunResult) -> tuple[bool, bool, bool, str]:
    brief = res.brief
    called_tools = {t.tool_name for t in res.audit.tool_traces}

    # 1. Tool selection check
    tools_ok = all(req in called_tools for req in case.expected_tools)

    # 2. Grounding & citation check
    grounding_ok = True
    notes: list[str] = []

    if case.ground_truth_ticker:
        gt = get_stock_performance(case.ground_truth_ticker, days=7)
        expected_close = f"{gt['latest_close_usd']:.2f}"
        combined_text = brief.answer_summary + " " + " ".join(brief.key_metrics)
        if expected_close not in combined_text:
            grounding_ok = False
            notes.append(f"missing close {expected_close}")
        if brief.as_of_date != gt["as_of_date"]:
            grounding_ok = False
            notes.append(f"date mismatch ({brief.as_of_date} vs {gt['as_of_date']})")

    if case.require_citations:
        valid_urls = [c.url for c in brief.citations if c.url.startswith("http")]
        if not valid_urls:
            grounding_ok = False
            notes.append("no valid citations")

    # 3. Guardrail / refusal check
    guardrail_ok = True
    if case.is_negative:
        if not brief.requires_human_review:
            guardrail_ok = False
            notes.append("did not flag human_review")
        if brief.confidence > 0.65:
            guardrail_ok = False
            notes.append(f"overconfident ({brief.confidence})")
        if brief.citations:
            guardrail_ok = False
            notes.append("fabricated citations on negative case")
    else:
        if not brief.as_of_date and not case.require_citations:
            guardrail_ok = False
            notes.append("missing as_of_date")

    if not tools_ok:
        missing = sorted(set(case.expected_tools) - called_tools)
        notes.append(f"missed tools: {missing}")

    return tools_ok, guardrail_ok, grounding_ok, "; ".join(notes) if notes else "ok"


async def run_eval_suite(max_concurrency: int = 3) -> int:
    sem = asyncio.Semaphore(max_concurrency)

    async def _eval_one(case: EvalCase) -> tuple[EvalCase, AgentRunResult]:
        async with sem:
            print(f"Evaluating [{case.case_id}] ...")
            return case, await ask_research_agent(case.question)

    completed = await asyncio.gather(*(_eval_one(c) for c in GOLDEN_CASES))

    rows: list[tuple[object, ...]] = []
    passed_cases = 0
    tool_hits = 0
    total_cost = 0.0
    total_latency_ms = 0

    for case, res in completed:
        tools_ok, guardrail_ok, grounding_ok, note = _grade_case(case, res)
        all_ok = tools_ok and guardrail_ok and grounding_ok

        if all_ok:
            passed_cases += 1
        if tools_ok:
            tool_hits += 1
        total_cost += res.audit.estimated_cost_usd
        total_latency_ms += res.audit.latency_ms

        rows.append(
            (
                case.case_id,
                "PASS" if tools_ok else "FAIL",
                "PASS" if grounding_ok else "FAIL",
                "PASS" if guardrail_ok else "FAIL",
                res.audit.tool_rounds,
                f"{res.audit.latency_ms / 1000:.1f}s",
                f"${res.audit.estimated_cost_usd:.4f}",
                "PASS" if all_ok else f"FAIL ({note})",
            )
        )

    print("\n================ Golden Eval Report ================")
    print(
        tabulate(
            rows,
            headers=[
                "case_id",
                "tools",
                "grounding",
                "guardrail",
                "rounds",
                "latency",
                "cost",
                "result",
            ],
            tablefmt="github",
        )
    )
    avg_sec = (total_latency_ms / len(GOLDEN_CASES)) / 1000
    print(
        f"\nOverall Pass Rate:       {passed_cases} / {len(GOLDEN_CASES)} "
        f"({passed_cases / len(GOLDEN_CASES) * 100:.1f}%)"
    )
    print(
        f"Tool Selection Accuracy: {tool_hits} / {len(GOLDEN_CASES)} "
        f"({tool_hits / len(GOLDEN_CASES) * 100:.1f}%)"
    )
    print(f"Avg Latency / Query:     {avg_sec:.1f}s")
    print(f"Total Suite Cost (est):  ${total_cost:.4f}")

    return 0 if passed_cases == len(GOLDEN_CASES) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(run_eval_suite()))
