#!/usr/bin/env python3
"""Runs the eval cases directly against the eligibility agent + guardrail
pipeline (skipping the chat layer) and reports pass/fail per case.

Usage:
    python evals/run_evals.py
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic
from dotenv import load_dotenv

from cases import CASES

from src.agents.eligibility_agent import decide_eligibility
from src.guardrails import apply_guardrails
from src.models import ReturnFacts


def main() -> None:
    load_dotenv()

    try:
        client = anthropic.Anthropic()
    except Exception as exc:
        print(f"Failed to create Anthropic client: {exc}", file=sys.stderr)
        sys.exit(1)

    passed = 0
    failed = 0

    for case in CASES:
        facts = ReturnFacts.model_validate(case["facts"])
        today = date.fromisoformat(case["today"])

        llm_decision = decide_eligibility(client, facts, case["today"])
        guarded = apply_guardrails(facts, llm_decision, today=today)

        expected = case["expected_status"]
        actual = guarded.decision.status
        ok = actual == expected

        passed += ok
        failed += not ok

        marker = "PASS" if ok else "FAIL"
        print(f"[{marker}] {case['id']}")
        print(f"       {case['description']}")
        print(f"       expected={expected}  llm_raw={llm_decision.status}  final={actual}")
        if guarded.overridden:
            print(f"       guardrail overrode the LLM: {guarded.override_notes}")
        if not ok:
            print(f"       reason given: {guarded.decision.reason}")
        print()

    total = passed + failed
    print(f"{passed}/{total} passed")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
