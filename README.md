# Brimlo Returns Assistant

A multi-agent customer support workflow for e-commerce returns. A customer
chats with a support agent, which gathers the facts needed for a return and
hands them to an eligibility engine; a deterministic guardrail layer
double-checks that decision against the hard parts of the policy before a
mock return-processing unit "issues" a label.

Talk to it through a web chat UI with photo upload support.

## Architecture

```
customer
   │
   ▼
support_agent.py  ───(submit_return_request tool)───┐
   ▲  (final reply, informed by the result below)    │
   │                                                  ▼
   │                                     eligibility_agent.py
   │                                     (Claude + policy, structured output)
   │                                                  │
   │                                                  ▼
   │                                        guardrails.py
   │                                (deterministic policy re-check / override)
   │                                                  │
   │                                                  ▼
   └──────────────────────────────────── processing_agent.py (mock)
                                          writes output/returns_log.jsonl
```

- **`src/agents/support_agent.py`** — the only agent that talks to the
  customer. Answers policy questions, gathers facts (including looking at any
  photos the customer attaches), and calls `submit_return_request` when the
  customer wants to proceed. It never states an eligibility decision itself.
- **`src/agents/eligibility_agent.py`** — a Claude call, given only the
  structured facts (not the conversation) plus the full policy text, that
  returns a structured `EligibilityDecision`.
- **`src/guardrails.py`** — pure Python. Re-derives the objective parts of
  the policy (return window incl. holiday extension, final-sale status,
  non-returnable categories, tags-attached, defective-claim photo
  requirement) directly from the facts and overrides the LLM's decision
  when it conflicts, or downgrades to `needs_more_info` / `human_review`
  when a fact needed to verify a rule is missing or ambiguous. This is the
  layer that keeps the eligibility agent from hallucinating an approval.
- **`src/agents/processing_agent.py`** — mock. For an approved return it
  fabricates a label ID and tracking number; every decision (approved or
  not) is logged to `output/returns_log.jsonl` for inspection.
- **`src/orchestrator.py`** — the manual loop wiring the above together for
  one conversation. Accepts optional photo attachments alongside text.
- **`web/`** — FastAPI backend (`server.py`) + a vanilla HTML/CSS/JS chat UI
  (`static/`) on top of the orchestrator. Each browser session gets its own
  isolated conversation via an httponly session cookie (no login — this is
  session isolation, not authentication).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in your own ANTHROPIC_API_KEY
```

## Run the web app

```bash
uvicorn web.server:app --reload --port 8787
```

Then open **http://127.0.0.1:8787**. Supports drag-and-drop / click-to-attach
photos (e.g. for a defective-item claim), multiple images per message, and a
lightbox viewer.

## Run the eval suite

```bash
python evals/run_evals.py
```

This runs a set of scripted return-request scenarios (`evals/cases.py`)
directly through the eligibility agent + guardrails (skipping the chat
layer) and checks the resulting status against the expected outcome for
each — including cases designed to catch the eligibility agent getting it
wrong and the guardrail layer correcting it.

## Notes

- Edit the policy in `policy/return_policy.md` — picked up automatically, no restart needed.
- `output/returns_log.jsonl` is a mock return-processing log. Delete it to reset.
- Web sessions are in-memory, single-process only.
- Eligibility facts (delivery date, final sale status, etc.) are self-reported by the customer/agent — not verified against a real order system.
- `cli.py` is a terminal entry point kept for quick regression checks against the same pipeline; not a documented user-facing interface.
