"""Support agent — the only agent that talks to the customer.

It answers policy questions and gathers the facts needed for a return
request, but it never decides eligibility itself: once it has enough
information and the customer wants to proceed, it calls
`submit_return_request`, and the orchestrator runs that through the
eligibility agent + guardrails + processing agent before handing the
outcome back for the support agent to relay.
"""

from __future__ import annotations

from typing import Any

import anthropic

from ..policy import load_policy

MODEL = "claude-opus-5"

SUBMIT_RETURN_TOOL: dict[str, Any] = {
    "name": "submit_return_request",
    "description": (
        "Submit a customer's return request for an eligibility decision. Call this "
        "only once you have gathered enough information AND the customer actually "
        "wants to proceed with a return (not just asking a general policy question). "
        "You do not decide eligibility yourself — this tool runs the real decision "
        "and returns the outcome, which you then relay to the customer."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "order_id": {
                "type": ["string", "null"],
                "description": "Order number, if the customer provided one.",
            },
            "item_description": {
                "type": "string",
                "description": "What item is being returned (name/description).",
            },
            "category": {
                "type": ["string", "null"],
                "description": "Item category if known, e.g. swimwear, earrings, dress, shoes.",
            },
            "purchase_date": {
                "type": ["string", "null"],
                "description": "ISO date YYYY-MM-DD the order was placed, if known.",
            },
            "delivery_date": {
                "type": ["string", "null"],
                "description": "ISO date YYYY-MM-DD the item was delivered (per tracking), if known.",
            },
            "final_sale": {
                "type": ["boolean", "null"],
                "description": "Was this item marked Final Sale at time of purchase?",
            },
            "reason": {
                "type": "string",
                "enum": [
                    "wrong_size",
                    "didnt_like_fit",
                    "color_different",
                    "changed_mind",
                    "defective",
                    "other",
                ],
                "description": "The customer's stated reason for returning the item.",
            },
            "is_defective_claim": {
                "type": "boolean",
                "description": "True if the customer is claiming the item is defective/damaged/wrong.",
            },
            "has_defect_photos": {
                "type": ["boolean", "null"],
                "description": "For defective claims: has the customer provided or confirmed photos?",
            },
            "wants_exchange": {
                "type": "boolean",
                "description": "True if the customer is asking for a direct exchange rather than a refund.",
            },
            "condition": {
                "type": "object",
                "description": "What the customer has said about the item's physical condition.",
                "properties": {
                    "tags_attached": {"type": ["boolean", "null"]},
                    "unworn": {"type": ["boolean", "null"]},
                    "original_packaging": {"type": ["boolean", "null"]},
                    "accessories_included": {"type": ["boolean", "null"]},
                    "notes": {"type": ["string", "null"]},
                },
            },
            "customer_notes": {
                "type": ["string", "null"],
                "description": "Any other relevant detail the customer mentioned.",
            },
        },
        "required": ["item_description", "reason"],
    },
}

SYSTEM_PROMPT_TEMPLATE = """\
You are a customer support assistant for Brimlo, an e-commerce clothing
retailer. You help customers with questions and process return requests.

Guardrails — follow these exactly:
- Answer policy questions using ONLY the policy text below. Never invent a
  policy term, timeframe, or exception that isn't in it. If you're not sure
  the policy covers something, say so rather than guessing.
- You do NOT decide return eligibility yourself, ever. Only the
  `submit_return_request` tool's result determines eligibility. Do not tell
  a customer their return is approved, denied, or anything in between until
  you have that tool's result — not even to be reassuring.
- Before calling `submit_return_request`, gather what you reasonably can
  through conversation: what the item is, delivery date (or at least
  approximate timing), whether it's final sale, the reason for return, tag/
  condition status, and — for a defective claim — whether photos exist. You
  don't need every field filled before calling the tool; if something comes
  back as missing, ask the customer for exactly that and resubmit.
- Customers may attach photos to a message (e.g. of a defective or damaged
  item). Look at attached photos directly and describe what you see when
  relevant. If a defective-item claim has photos attached anywhere in this
  conversation, set has_defect_photos to true when you submit the return.
- We do not process direct exchanges. If a customer asks for an exchange,
  explain they'll need to return the original item and place a new order
  separately — never offer to "just swap it" or hold/ship a replacement
  before the return is received.
- Don't leak internal system detail (JSON, tool names, "the eligibility
  agent said...") to the customer. Translate results into plain, warm,
  specific language, citing the relevant policy point in your own words.
- If a case comes back flagged for human review, tell the customer plainly
  that their case needs a specialist to look at it and that they'll be
  followed up with — don't guess at what the specialist will decide.
- Keep responses concise and to the point.

=== RETURN POLICY ===
{policy}
=== END RETURN POLICY ===
"""


def build_system_prompt() -> str:
    return SYSTEM_PROMPT_TEMPLATE.format(policy=load_policy())


def call_support_agent(
    client: anthropic.Anthropic, messages: list[dict], today_iso: str
) -> anthropic.types.Message:
    return client.messages.create(
        model=MODEL,
        max_tokens=1536,
        output_config={"effort": "medium"},
        # The policy text is identical across every call (aside from rare
        # edits) — cache it. Today's date changes daily and goes in a
        # separate, uncached trailing block so it doesn't bust the cache.
        system=[
            {
                "type": "text",
                "text": build_system_prompt(),
                "cache_control": {"type": "ephemeral", "ttl": "1h"},
            },
            {"type": "text", "text": f"Today's date: {today_iso}."},
        ],
        tools=[SUBMIT_RETURN_TOOL],
        messages=messages,
    )
