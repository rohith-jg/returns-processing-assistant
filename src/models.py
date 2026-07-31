from typing import Literal, Optional

from pydantic import BaseModel, Field


class ItemCondition(BaseModel):
    tags_attached: Optional[bool] = None
    unworn: Optional[bool] = None
    original_packaging: Optional[bool] = None
    accessories_included: Optional[bool] = None
    notes: Optional[str] = None


class ReturnFacts(BaseModel):
    """Structured facts about a single return request, gathered by the support agent."""

    order_id: Optional[str] = None
    item_description: str
    category: Optional[str] = Field(
        default=None,
        description="Free-text item category, e.g. 'swimwear', 'earrings', 'dress', 'electronics'.",
    )
    purchase_date: Optional[str] = Field(default=None, description="ISO date YYYY-MM-DD")
    delivery_date: Optional[str] = Field(default=None, description="ISO date YYYY-MM-DD")
    final_sale: Optional[bool] = None
    reason: str = Field(
        description="wrong_size | didnt_like_fit | color_different | changed_mind | defective | other"
    )
    is_defective_claim: bool = False
    has_defect_photos: Optional[bool] = None
    wants_exchange: bool = False
    condition: ItemCondition = Field(default_factory=ItemCondition)
    customer_notes: Optional[str] = None


class EligibilityDecision(BaseModel):
    status: Literal["eligible", "not_eligible", "needs_more_info", "human_review"]
    reason: str = Field(description="Customer-facing explanation, grounded in the policy.")
    policy_citations: list[str] = Field(default_factory=list)
    refund_type: Optional[Literal["full", "partial", "store_credit", "none"]] = None
    return_shipping: Optional[Literal["free", "customer_pays", "n/a"]] = None
    return_required: bool = True
    missing_fields: list[str] = Field(default_factory=list)


class GuardedDecision(BaseModel):
    """Final decision after deterministic guardrail checks, plus an audit trail."""

    decision: EligibilityDecision
    overridden: bool = False
    override_notes: list[str] = Field(default_factory=list)
