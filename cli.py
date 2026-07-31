#!/usr/bin/env python3
"""CLI chat loop for the returns support assistant.

Usage:
    python cli.py
"""

from __future__ import annotations

import sys

from dotenv import load_dotenv

from src.orchestrator import ReturnsOrchestrator


def main() -> None:
    load_dotenv()

    try:
        orchestrator = ReturnsOrchestrator()
    except Exception as exc:  # missing/invalid API key, etc.
        print(f"Failed to start: {exc}", file=sys.stderr)
        sys.exit(1)

    print("Brimlo Support — type your message ('quit' to exit)\n")
    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_input:
            continue
        if user_input.lower() in {"quit", "exit"}:
            break

        reply = orchestrator.send(user_input)
        print(f"\nAgent: {reply}\n")


if __name__ == "__main__":
    main()
