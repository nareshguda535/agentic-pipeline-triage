# Agentic Pipeline Triage — LangGraph Agent with Tools

An AI agent that triages failed data-pipeline runs: it reads a failure log,
classifies the failure with a signature tool, looks up the matching runbook,
estimates blast radius (pipeline + affected tables), and produces a concrete,
ordered remediation plan with an incident summary.

## What it demonstrates

- Agent orchestration as a **LangGraph state graph**
  (`classify → runbook → plan`), with an identical sequential fallback when
  LangGraph isn't installed — same state, same outputs
- Tool design: small, deterministic, individually testable tools
  (`classify_failure`, `lookup_runbook`, `estimate_blast_radius`,
  `propose_plan`) — the pattern used by production triage bots, where known
  error signatures are matched first and the LLM reasons second
- A curated runbook (`runbook.json`) covering schema mismatch, executor OOM,
  expired credentials, source timeouts and DQ failures
- Demo mode with **no API keys**: summaries are written by a deterministic
  template and labelled `[DEMO MODE]`. With `OPENAI_API_KEY` or the
  `AZURE_OPENAI_*` variables set, a LangChain chat model writes the summary
  instead — and if that call fails, the agent falls back to the template
  rather than failing the triage

## Tech stack

Python · LangGraph · LangChain (OpenAI / Azure OpenAI) · JSON runbook

## Architecture

```mermaid
flowchart LR
    LOG[Failure log] --> C{{classify tool<br/>error signatures}}
    C --> R{{runbook lookup tool}}
    R --> B{{blast-radius tool}}
    B --> P{{plan composer}}
    P --> S[Summary<br/>template demo / LLM live]
    S --> OUT[Triage report]
```

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # demo also runs with no installs (stdlib only)
```

## Run the demo

```bash
python demo.py                          # triages all three sample logs
python demo.py sample_logs/job_oom.log  # triage a single log
```

Output is printed per incident and saved to `reports/triage_report.md`.

## Project structure

```
agent.py       LangGraph graph + fallback runner + summary generation
tools.py       the four agent tools (classification, runbook, blast radius, plan)
runbook.json   remediation runbook per failure category
sample_logs/   three synthetic failure logs (schema, OOM, expired credential)
demo.py        CLI runner + report writer
```

## Skills demonstrated

Agentic AI design · LangGraph state machines · tool/function calling ·
deterministic-vs-LLM task decomposition · runbook engineering · incident
triage for data pipelines · graceful degradation (LLM → template, LangGraph →
sequential)
