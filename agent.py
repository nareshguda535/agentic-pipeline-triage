"""Agentic pipeline-triage: log -> classify -> runbook -> remediation plan.

Orchestration: a LangGraph StateGraph with three tool-calling nodes when
langgraph is installed; an identical sequential runner when it is not. The
graph shape, state and outputs are the same either way (``engine`` in the
result tells you which ran).

Generation: in demo mode (default) the incident summary is written by a
deterministic template — no API key needed and output is reproducible. When
OPENAI_API_KEY / AZURE_OPENAI_* are set and langchain-openai is installed,
an LLM writes the summary instead; the classification, runbook lookup and
plan still come from the deterministic tools.
"""
from __future__ import annotations

import os
from typing import TypedDict

import tools


class TriageState(TypedDict, total=False):
    source_name: str
    log_text: str
    category: str
    matched_signature: str | None
    runbook: dict
    blast_radius: dict
    plan: dict
    summary: str
    mode: str


# ------------------------------------------------------------------- nodes
def node_classify(state: TriageState) -> TriageState:
    result = tools.classify_failure(state["log_text"])
    return {**state, "category": result["category"],
            "matched_signature": result["matched_signature"]}


def node_runbook(state: TriageState) -> TriageState:
    return {
        **state,
        "runbook": tools.lookup_runbook(state["category"]),
        "blast_radius": tools.estimate_blast_radius(state["log_text"]),
    }


def node_plan(state: TriageState) -> TriageState:
    plan = tools.propose_plan(state["category"], state["runbook"], state["blast_radius"])
    summary, mode = _summarise(state["source_name"], plan, state["matched_signature"])
    return {**state, "plan": plan, "summary": summary, "mode": mode}


def _summarise(source_name: str, plan: dict, signature: str | None) -> tuple[str, str]:
    """LLM summary when configured, otherwise a deterministic template."""
    if os.getenv("OPENAI_API_KEY") or (
        os.getenv("AZURE_OPENAI_API_KEY") and os.getenv("AZURE_OPENAI_ENDPOINT")
    ):
        try:
            return _llm_summary(plan), "live-llm"
        except Exception:
            pass  # fall through to the template — triage must never hard-fail
    blast = plan["blast_radius"]
    tables = ", ".join(blast["affected_tables"]) or "no tables identified"
    summary = (
        f"[DEMO MODE — template summary, no LLM was called] "
        f"{source_name}: {plan['title']} (severity: {plan['severity']}). "
        f"Pipeline '{blast['pipeline']}' failed; matched signature: {signature or 'none'}. "
        f"Affected: {tables}. "
        f"Most likely cause: {plan['likely_causes'][0]}. "
        f"Recommended plan has {len(plan['steps'])} steps, starting with: {plan['steps'][0]}"
    )
    return summary, "demo"


def _llm_summary(plan: dict) -> str:
    from langchain_core.messages import HumanMessage, SystemMessage

    if os.getenv("AZURE_OPENAI_API_KEY") and os.getenv("AZURE_OPENAI_ENDPOINT"):
        from langchain_openai import AzureChatOpenAI

        llm = AzureChatOpenAI(
            azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01"),
            temperature=0,
        )
    else:
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), temperature=0)
    messages = [
        SystemMessage(content="You are an SRE assistant. Summarise this data-pipeline "
                              "incident and remediation plan in 3-4 sentences for an on-call engineer."),
        HumanMessage(content=str(plan)),
    ]
    return str(llm.invoke(messages).content)


# ------------------------------------------------------------ orchestration
def _run_sequential(state: TriageState) -> TriageState:
    for node in (node_classify, node_runbook, node_plan):
        state = node(state)
    return state


def _run_langgraph(state: TriageState) -> TriageState:
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(TriageState)
    graph.add_node("classify", node_classify)
    graph.add_node("runbook", node_runbook)
    graph.add_node("plan", node_plan)
    graph.add_edge(START, "classify")
    graph.add_edge("classify", "runbook")
    graph.add_edge("runbook", "plan")
    graph.add_edge("plan", END)
    return graph.compile().invoke(state)


def run_triage(log_text: str, source_name: str = "pasted-log") -> dict:
    """Triage one failure log; returns the full result dict."""
    state: TriageState = {"source_name": source_name, "log_text": log_text}
    try:
        result = _run_langgraph(state)
        engine = "langgraph"
    except ImportError:
        result = _run_sequential(state)
        engine = "sequential-fallback"
    return {
        "source": source_name,
        "engine": engine,
        "mode": result["mode"],
        "category": result["category"],
        "matched_signature": result["matched_signature"],
        "plan": result["plan"],
        "summary": result["summary"],
    }
