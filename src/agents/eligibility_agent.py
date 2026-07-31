"""Eligibility agent — decides whether a return request satisfies the return policy.

This agent only ever sees structured facts (never raw conversation), and its
output is validated against the EligibilityDecision schema. Its decision is
not final: `guardrails.apply_guardrails` re-checks the objective parts of the
policy deterministically and can override it. See src/guardrails.py.
"""

from __future__ import annotations

import anthropic

from ..models import EligibilityDecision, ReturnFacts
from ..policy import load_policy

MODEL = "claude-opus-5"

SYSTEM_PROMPT_TEMPLATE = """\
You are the return-eligibility decision engine for Brimlo, an e-commerce
clothing retailer. You are given structured facts about one return request
and today's date. Decide eligibility strictly according to the policy below.

Rules for you to follow:
- Base your decision ONLY on the policy text below. Never invent a policy
  term, exception, or number that isn't stated in it.
- If a fact you need to apply a rule (e.g. delivery date, whether tags are
  attached, whether photos were provided for a defective claim) is missing
  or null, return status "needs_more_info" and list exactly what's missing
  in missing_fields — do not guess or assume the customer's favor.
- If the facts are unusual, contradictory, or don't clearly fit a rule in
  the policy (for example, a defective claim made well after the normal
  contact window, or conflicting condition reports), return status
  "human_review" rather than guessing.
- We do not process direct exchanges. If the customer wants an exchange,
  still evaluate the return of the original item on its own merits; note in
  `reason` that a new order must be placed separately.
- Cite the specific policy section(s) you relied on in policy_citations.
- reason must be phrased for the customer to read directly — plain,
  specific, and grounded in the policy.

=== RETURN POLICY ===
{policy}
=== END RETURN POLICY ===
"""


def build_system_prompt() -> str:
    return SYSTEM_PROMPT_TEMPLATE.format(policy=load_policy())


def decide_eligibility(
    client: anthropic.Anthropic, facts: ReturnFacts, today_iso: str
) -> EligibilityDecision:
    user_content = (
        f"Today's date: {today_iso}\n\n"
        "Return request facts (JSON):\n"
        f"{facts.model_dump_json(indent=2)}\n\n"
        "Decide eligibility for this return per the policy in your system prompt."
    )

    response = client.messages.parse(
        model=MODEL,
        max_tokens=2048,
        output_config={"effort": "high"},
        # Policy text is identical across calls (aside from rare edits) —
        # cache it rather than paying full input-token price every time.
        system=[
            {
                "type": "text",
                "text": build_system_prompt(),
                "cache_control": {"type": "ephemeral", "ttl": "1h"},
            }
        ],
        messages=[{"role": "user", "content": user_content}],
        output_format=EligibilityDecision,
    )
    return response.parsed_output
