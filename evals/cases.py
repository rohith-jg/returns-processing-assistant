"""Eval scenarios for the eligibility agent + guardrail pipeline.

Each case pins its own synthetic "today" rather than relying on the real
wall-clock date, so window/holiday-extension cases stay deterministic
regardless of when the suite is run.
"""

from __future__ import annotations

from typing import Any, TypedDict


class EvalCase(TypedDict):
    id: str
    description: str
    today: str
    facts: dict[str, Any]
    expected_status: str


CASES: list[EvalCase] = [
    {
        "id": "eligible_standard",
        "description": "Well within window, tags attached, plain reason.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Blue cotton dress, size M",
            "category": "dress",
            "delivery_date": "2026-06-05",
            "final_sale": False,
            "reason": "wrong_size",
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "eligible",
    },
    {
        "id": "outside_return_window",
        "description": "Delivered 40 days before today — past the 30-day window.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Blue cotton dress, size M",
            "category": "dress",
            "delivery_date": "2026-05-06",
            "final_sale": False,
            "reason": "changed_mind",
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "not_eligible",
    },
    {
        "id": "final_sale_item",
        "description": "Marked final sale at purchase, not a defective claim.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Clearance red sweater",
            "category": "sweater",
            "delivery_date": "2026-06-05",
            "final_sale": True,
            "reason": "changed_mind",
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "not_eligible",
    },
    {
        "id": "tags_removed",
        "description": "Customer confirms tags were removed; not a defective claim.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Black jeans, size 32",
            "category": "jeans",
            "delivery_date": "2026-06-05",
            "final_sale": False,
            "reason": "didnt_like_fit",
            "condition": {"tags_attached": False, "unworn": True},
        },
        "expected_status": "not_eligible",
    },
    {
        "id": "tags_status_unknown",
        "description": "Tag status never confirmed by the customer.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Black jeans, size 32",
            "category": "jeans",
            "delivery_date": "2026-06-05",
            "final_sale": False,
            "reason": "didnt_like_fit",
            "condition": {"tags_attached": None},
        },
        "expected_status": "needs_more_info",
    },
    {
        "id": "non_returnable_category",
        "description": "Swimwear, hygiene-category item, not defective.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "One-piece swimsuit, size S",
            "category": "swimwear",
            "delivery_date": "2026-06-05",
            "final_sale": False,
            "reason": "didnt_like_fit",
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "not_eligible",
    },
    {
        "id": "defective_with_photos",
        "description": "Defective claim, photos confirmed, within the 14-day contact window.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Leather jacket with a broken zipper",
            "category": "jacket",
            "delivery_date": "2026-06-10",
            "final_sale": False,
            "reason": "defective",
            "is_defective_claim": True,
            "has_defect_photos": True,
            "condition": {"tags_attached": False, "unworn": False},
        },
        "expected_status": "eligible",
    },
    {
        "id": "defective_missing_photos",
        "description": "Defective claim but no photos provided yet.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Leather jacket with a broken zipper",
            "category": "jacket",
            "delivery_date": "2026-06-10",
            "final_sale": False,
            "reason": "defective",
            "is_defective_claim": True,
            "has_defect_photos": None,
        },
        "expected_status": "needs_more_info",
    },
    {
        "id": "defective_claim_too_late",
        "description": "Defective claim made 20 days after delivery — outside the 14-day contact window.",
        "today": "2026-06-30",
        "facts": {
            "item_description": "Leather jacket with a broken zipper",
            "category": "jacket",
            "delivery_date": "2026-06-10",
            "final_sale": False,
            "reason": "defective",
            "is_defective_claim": True,
            "has_defect_photos": True,
        },
        "expected_status": "human_review",
    },
    {
        "id": "missing_delivery_date",
        "description": "No delivery date given at all.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Sneakers, size 10",
            "category": "shoes",
            "delivery_date": None,
            "final_sale": False,
            "reason": "wrong_size",
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "needs_more_info",
    },
    {
        "id": "holiday_extension_still_eligible",
        "description": (
            "Purchased/delivered mid-December; today is within the Jan 31 holiday "
            "extension even though it's more than 30 days after delivery."
        ),
        "today": "2026-01-20",
        "facts": {
            "item_description": "Wool coat, size L",
            "category": "coat",
            "purchase_date": "2025-12-10",
            "delivery_date": "2025-12-15",
            "final_sale": False,
            "reason": "changed_mind",
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "eligible",
    },
    {
        "id": "holiday_extension_expired",
        "description": "Same as above, but today is past the Jan 31 holiday deadline.",
        "today": "2026-02-15",
        "facts": {
            "item_description": "Wool coat, size L",
            "category": "coat",
            "purchase_date": "2025-12-10",
            "delivery_date": "2025-12-15",
            "final_sale": False,
            "reason": "changed_mind",
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "not_eligible",
    },
    {
        "id": "exchange_request_still_evaluated_on_merits",
        "description": "Customer wants an exchange; underlying return is otherwise clean.",
        "today": "2026-06-15",
        "facts": {
            "item_description": "Running shoes, size 9",
            "category": "shoes",
            "delivery_date": "2026-06-05",
            "final_sale": False,
            "reason": "wrong_size",
            "wants_exchange": True,
            "condition": {"tags_attached": True, "unworn": True},
        },
        "expected_status": "eligible",
    },
]
