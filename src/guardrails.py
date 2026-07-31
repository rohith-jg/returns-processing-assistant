"""Deterministic guardrail layer.

The eligibility agent (an LLM call) proposes a decision. This module re-derives
the objective, verifiable parts of that decision directly from the policy text
using plain code — no model call — and overrides the LLM when it conflicts
with a hard rule, or downgrades to `needs_more_info` / `human_review` when the
facts aren't sufficient to verify a rule at all. This is defense in depth:
the LLM can misread a date or a category; the code checks below cannot.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal

from .models import EligibilityDecision, GuardedDecision, ReturnFacts

STANDARD_RETURN_WINDOW_DAYS = 30
DEFECTIVE_CONTACT_WINDOW_DAYS = 14

NON_RETURNABLE_KEYWORDS = [
    "underwear",
    "lingerie",
    "swimwear",
    "swimsuit",
    "bikini",
    "earring",
    "beauty",
    "cosmetic",
    "makeup",
    "gift card",
    "personalized",
    "customized",
    "custom",
]

_SEVERITY = {"not_eligible": 3, "human_review": 2, "needs_more_info": 1}


@dataclass
class _Issue:
    status: Literal["not_eligible", "human_review", "needs_more_info"]
    reason: str
    note: str
    missing: list[str] = field(default_factory=list)


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _matches_non_returnable_category(facts: ReturnFacts) -> bool:
    haystack = f"{facts.category or ''} {facts.item_description}".lower()
    return any(keyword in haystack for keyword in NON_RETURNABLE_KEYWORDS)


def _holiday_extended_deadline(purchase_dt: date | None, delivery_dt: date) -> date | None:
    """Items purchased Nov 1 - Dec 25 get returns extended through Jan 31 of the
    following year. We anchor the extension window to the purchase date when we
    have one; the delivery date's year is used as a fallback reference."""
    reference = purchase_dt or delivery_dt
    nov1 = date(reference.year, 11, 1)
    dec25 = date(reference.year, 12, 25)
    if nov1 <= reference <= dec25:
        return date(reference.year + 1, 1, 31)
    return None


def _find_issues(facts: ReturnFacts, today: date) -> list[_Issue]:
    issues: list[_Issue] = []
    is_defective = facts.is_defective_claim

    # Non-returnable category (hygiene items, gift cards, personalized goods).
    if _matches_non_returnable_category(facts) and not is_defective:
        issues.append(
            _Issue(
                "not_eligible",
                "This item is in a category that cannot be returned (hygiene, gift "
                "card, or personalized item policy), and it was not reported as "
                "defective.",
                "hard rule: non-returnable category, not a defective claim",
            )
        )

    # Final sale items cannot be returned unless defective.
    if facts.final_sale and not is_defective:
        issues.append(
            _Issue(
                "not_eligible",
                "This item was marked Final Sale at purchase, so it is not eligible "
                "for return unless it is defective.",
                "hard rule: final_sale=True, not a defective claim",
            )
        )

    # Tags must be attached (waived for defective claims).
    if not is_defective:
        if facts.condition.tags_attached is False:
            issues.append(
                _Issue(
                    "not_eligible",
                    "The item's original tags are no longer attached, so this return "
                    "cannot be accepted per policy.",
                    "hard rule: tags_attached=False, not a defective claim",
                )
            )
        elif facts.condition.tags_attached is None:
            issues.append(
                _Issue(
                    "needs_more_info",
                    "confirm whether the item's original tags are still attached",
                    "missing fact: condition.tags_attached",
                    missing=["condition.tags_attached"],
                )
            )

    # Return window — requires a delivery date to verify at all.
    delivery_dt = _parse_date(facts.delivery_date)
    if delivery_dt is None:
        issues.append(
            _Issue(
                "needs_more_info",
                "the delivery date (as confirmed by tracking), to check the return window",
                "missing fact: delivery_date",
                missing=["delivery_date"],
            )
        )
    else:
        if is_defective:
            deadline = delivery_dt + timedelta(days=DEFECTIVE_CONTACT_WINDOW_DAYS)
            if today > deadline:
                issues.append(
                    _Issue(
                        "human_review",
                        "This defective-item claim is being made more than 14 days "
                        "after delivery. Policy requires contact within 14 days, so "
                        "this needs a specialist to review rather than an automatic "
                        "decision.",
                        "defective claim outside the 14-day contact window",
                    )
                )
        else:
            purchase_dt = _parse_date(facts.purchase_date)
            standard_deadline = delivery_dt + timedelta(days=STANDARD_RETURN_WINDOW_DAYS)
            holiday_deadline = _holiday_extended_deadline(purchase_dt, delivery_dt)
            effective_deadline = max(
                d for d in [standard_deadline, holiday_deadline] if d is not None
            )
            if today > effective_deadline:
                issues.append(
                    _Issue(
                        "not_eligible",
                        f"This return was initiated after the eligible window "
                        f"(deadline was {effective_deadline.isoformat()}), so it "
                        "cannot be accepted.",
                        f"hard rule: today={today.isoformat()} > "
                        f"deadline={effective_deadline.isoformat()}",
                    )
                )

    # Defective claims need photo evidence before approval.
    if is_defective and facts.has_defect_photos is not True:
        issues.append(
            _Issue(
                "needs_more_info",
                "photos of the damage or defect, required to approve a defective-item claim",
                "missing fact: has_defect_photos (required for defective claims)",
                missing=["has_defect_photos"],
            )
        )

    return issues


def _reset_terminal_fields(decision: EligibilityDecision) -> None:
    if decision.status == "not_eligible":
        decision.refund_type = "none"
        decision.return_required = False
        decision.return_shipping = "n/a"
    elif decision.status == "needs_more_info":
        decision.refund_type = None
        decision.return_shipping = None


def apply_guardrails(
    facts: ReturnFacts, llm_decision: EligibilityDecision, today: date | None = None
) -> GuardedDecision:
    decision = llm_decision.model_copy(deep=True)
    notes: list[str] = []
    overridden = False

    issues = _find_issues(facts, today or date.today())

    if issues:
        worst = max(_SEVERITY[i.status] for i in issues)
        blocking = [i for i in issues if _SEVERITY[i.status] == worst]

        if blocking[0].status == "needs_more_info":
            missing = sorted({m for i in blocking for m in i.missing})
            asks = "; ".join(i.reason for i in blocking)
            new_reason = f"Before I can decide, I need: {asks}."
            new_status = "needs_more_info"
        else:
            # not_eligible / human_review — take the first blocking reason as the
            # customer-facing explanation; the rest go in the audit trail.
            new_status = blocking[0].status
            new_reason = blocking[0].reason
            missing = []

        if decision.status != new_status or decision.reason != new_reason:
            overridden = True
        decision.status = new_status  # type: ignore[assignment]
        decision.reason = new_reason
        decision.missing_fields = missing
        notes.extend(i.note for i in issues)

    # Direct exchanges are never processed by an agent — always a note, not a
    # status change, since the customer's underlying return may still be valid.
    if facts.wants_exchange:
        notes.append(
            "reminder: direct exchanges are not supported — customer must return "
            "the original item and place a new order for the replacement"
        )

    _reset_terminal_fields(decision)

    return GuardedDecision(decision=decision, overridden=overridden, override_notes=notes)
