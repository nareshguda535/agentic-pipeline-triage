"""Demo: triage every sample log and write a combined incident report.

    python demo.py
    python demo.py sample_logs/job_oom.log
"""
from __future__ import annotations

import sys
from pathlib import Path

from agent import run_triage

ROOT = Path(__file__).parent


def format_result(result: dict) -> str:
    plan = result["plan"]
    lines = [
        f"### {result['source']} — {plan['title']}",
        f"- Category: `{result['category']}` | Severity: **{plan['severity']}** "
        f"| Engine: {result['engine']} | Mode: {result['mode']}",
        f"- Pipeline: `{plan['blast_radius']['pipeline']}` "
        f"| Affected tables: {', '.join(plan['blast_radius']['affected_tables']) or 'none identified'}",
        f"- Summary: {result['summary']}",
        "- Remediation plan:",
    ]
    lines += [f"  {i}. {step}" for i, step in enumerate(plan["steps"], 1)]
    return "\n".join(lines)


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]] or sorted((ROOT / "sample_logs").glob("*.log"))
    print("=== Agentic pipeline-triage demo ===")
    sections = []
    for path in paths:
        result = run_triage(path.read_text(), path.name)
        text = format_result(result)
        print("\n" + text)
        sections.append(text)
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "triage_report.md").write_text(
        "# Pipeline triage report (synthetic logs)\n\n" + "\n\n".join(sections) + "\n"
    )
    print(f"\nTriage complete for {len(paths)} log(s). Report: reports/triage_report.md")


if __name__ == "__main__":
    main()
