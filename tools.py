"""Tools the triage agent can call.

In a LangGraph/LangChain deployment these would be wrapped as structured
tools; here they are plain, individually testable functions with the same
signatures. Classification is signature-based (deterministic), which is how
production triage bots usually start: known error patterns first, LLM
reasoning second.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

RUNBOOK_PATH = Path(__file__).parent / "runbook.json"

# Ordered (category, regex) signatures — first match wins.
SIGNATURES: list[tuple[str, str]] = [
    ("credential_expired", r"AADSTS7000222|client secret.*expired|403.*auth|failed to authenticate"),
    ("schema_mismatch", r"SCHEMA_MISMATCH|cannot resolve .* given input columns|Column .* not found"),
    ("out_of_memory", r"OutOfMemoryError|exceeding memory limits|FetchFailedException"),
    ("source_timeout", r"Connection timed out|SocketTimeoutException|Read timed out"),
    ("data_quality_failure", r"DataQualityError|critical check.*failed|DQ check failed"),
]

TABLE_PATTERNS = [
    re.compile(r"table\s+([a-z][\w]*\.[\w]+)", re.I),                    # "table silver.orders"
    re.compile(r"\b((?:bronze|silver|gold)\.[\w]+)\b", re.I),            # layer-qualified names
    re.compile(r"landed for\s+([a-z][\w]*\.[\w]+)", re.I),               # "data landed for erp.x"
]
PIPELINE_PATTERN = re.compile(r"Pipeline '([\w]+)'")


def classify_failure(log_text: str) -> dict:
    """Tool: classify a pipeline failure log into a runbook category."""
    for category, pattern in SIGNATURES:
        match = re.search(pattern, log_text, re.IGNORECASE)
        if match:
            return {"category": category, "matched_signature": match.group(0)[:80]}
    return {"category": "unknown", "matched_signature": None}


def lookup_runbook(category: str) -> dict:
    """Tool: fetch the runbook entry for a failure category."""
    runbook = json.loads(RUNBOOK_PATH.read_text())
    return runbook.get(category, runbook["unknown"])


def estimate_blast_radius(log_text: str) -> dict:
    """Tool: extract the pipeline name and affected tables mentioned in the log."""
    pipeline = PIPELINE_PATTERN.search(log_text)
    tables = sorted(
        {m.group(1) for pattern in TABLE_PATTERNS for m in pattern.finditer(log_text)}
    )
    stale = re.search(r"stale since ([\d:]+)", log_text)
    return {
        "pipeline": pipeline.group(1) if pipeline else "unknown",
        "affected_tables": tables,
        "stale_since": stale.group(1) if stale else None,
    }


def propose_plan(category: str, runbook: dict, blast: dict) -> dict:
    """Tool: assemble a concrete remediation plan from runbook + context."""
    steps = list(runbook["remediation"])
    if blast["affected_tables"]:
        steps.append(
            "Verify affected table(s) after the fix: " + ", ".join(blast["affected_tables"])
        )
    return {
        "category": category,
        "severity": runbook["severity"],
        "title": runbook["title"],
        "likely_causes": runbook["likely_causes"],
        "steps": steps,
        "blast_radius": blast,
    }
