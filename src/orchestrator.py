"""Ties the support agent, eligibility agent, guardrails, and processing agent
together into one turn-taking conversation loop."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

import anthropic

from .agents.eligibility_agent import decide_eligibility
from .agents.processing_agent import submit_to_processing_unit
from .agents.support_agent import call_support_agent
from .guardrails import apply_guardrails
from .models import ReturnFacts


@dataclass
class ImageAttachment:
    media_type: str  # e.g. "image/png", "image/jpeg"
    data_b64: str  # base64-encoded image bytes


class ReturnsOrchestrator:
    def __init__(self, client: anthropic.Anthropic | None = None):
        self.client = client or anthropic.Anthropic()
        self.messages: list[dict] = []

    def send(self, user_message: str, images: list[ImageAttachment] | None = None) -> str:
        """Send one customer message (optionally with photo attachments) and
        return the support agent's reply, running the full submit ->
        eligibility -> guardrails -> processing pipeline in between if the
        agent calls the submit tool."""
        content: list[dict] = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": image.media_type,
                    "data": image.data_b64,
                },
            }
            for image in (images or [])
        ]
        if user_message:
            content.append({"type": "text", "text": user_message})
        if not content:
            raise ValueError("send() requires a message, at least one image, or both")

        # Snapshot so a failed turn (bad image, transient API error, ...) can be
        # rolled back instead of leaving a broken turn stuck in history forever
        # — without this, one failed send permanently poisons every later
        # message in the conversation.
        checkpoint = len(self.messages)
        self.messages.append({"role": "user", "content": content})
        today_iso = date.today().isoformat()

        try:
            while True:
                response = call_support_agent(self.client, self.messages, today_iso)
                self.messages.append({"role": "assistant", "content": response.content})

                tool_uses = [block for block in response.content if block.type == "tool_use"]
                if not tool_uses:
                    return "".join(
                        block.text for block in response.content if block.type == "text"
                    )

                tool_results = []
                for tool_use in tool_uses:
                    if tool_use.name == "submit_return_request":
                        result_text = self._handle_submit(tool_use.input, today_iso)
                    else:
                        result_text = json.dumps({"error": f"unknown tool: {tool_use.name}"})
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": tool_use.id,
                            "content": result_text,
                        }
                    )
                self.messages.append({"role": "user", "content": tool_results})
                # Loop again: the support agent sees the tool result and responds.
        except Exception:
            del self.messages[checkpoint:]
            raise

    def _handle_submit(self, raw_input: dict, today_iso: str) -> str:
        facts = ReturnFacts.model_validate(raw_input)
        llm_decision = decide_eligibility(self.client, facts, today_iso)
        guarded = apply_guardrails(facts, llm_decision, today=date.fromisoformat(today_iso))
        processing = submit_to_processing_unit(facts, guarded)

        payload = {
            "status": guarded.decision.status,
            "reason": guarded.decision.reason,
            "policy_citations": guarded.decision.policy_citations,
            "refund_type": guarded.decision.refund_type,
            "return_required": guarded.decision.return_required,
            "return_shipping": guarded.decision.return_shipping,
            "missing_fields": guarded.decision.missing_fields,
            "processing": {
                "submitted": processing.submitted,
                "label_id": processing.label_id,
                "tracking_number": processing.tracking_number,
                "carrier": processing.carrier,
                "label_valid_until": processing.label_valid_until,
                "message": processing.message,
            },
        }
        return json.dumps(payload)
