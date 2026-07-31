"""Processing agent — mock integration with the return-processing unit.

Real return-label generation and shipping are external systems this project
doesn't have access to. This module simulates that boundary: for an approved
return it fabricates a plausible prepaid-label record, and for every decision
(approved or not) it appends an auditable JSON record to
output/returns_log.jsonl so the pipeline's behavior can be inspected.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from ..models import GuardedDecision, ReturnFacts

OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "output"
LOG_PATH = OUTPUT_DIR / "returns_log.jsonl"


@dataclass
class ProcessingResult:
    submitted: bool
    label_id: Optional[str] = None
    tracking_number: Optional[str] = None
    carrier: Optional[str] = None
    label_valid_until: Optional[str] = None
    message: str = ""


def _append_log(record: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a") as f:
        f.write(json.dumps(record) + "\n")


def submit_to_processing_unit(facts: ReturnFacts, guarded: GuardedDecision) -> ProcessingResult:
    decision = guarded.decision
    timestamp = datetime.utcnow().isoformat() + "Z"

    if decision.status != "eligible":
        _append_log(
            {
                "timestamp": timestamp,
                "order_id": facts.order_id,
                "item_description": facts.item_description,
                "decision_status": decision.status,
                "reason": decision.reason,
                "guardrail_overridden": guarded.overridden,
                "guardrail_notes": guarded.override_notes,
                "label_generated": False,
            }
        )
        return ProcessingResult(
            submitted=False, message="No label generated; return not approved."
        )

    label_id = f"RET-{uuid.uuid4().hex[:10].upper()}"
    tracking_number = f"9400{uuid.uuid4().int % 10**18:018d}"
    label_valid_until = (date.today() + timedelta(days=14)).isoformat()
    carrier = "USPS"
    needs_label = decision.return_required

    _append_log(
        {
            "timestamp": timestamp,
            "order_id": facts.order_id,
            "item_description": facts.item_description,
            "decision_status": decision.status,
            "refund_type": decision.refund_type,
            "return_required": decision.return_required,
            "return_shipping": decision.return_shipping,
            "guardrail_overridden": guarded.overridden,
            "guardrail_notes": guarded.override_notes,
            "label_generated": needs_label,
            "label_id": label_id if needs_label else None,
            "tracking_number": tracking_number if needs_label else None,
            "carrier": carrier if needs_label else None,
            "label_valid_until": label_valid_until if needs_label else None,
        }
    )

    if needs_label:
        message = (
            f"Return approved. Prepaid {carrier} label {label_id} generated "
            f"(valid until {label_valid_until}); tracking number {tracking_number}."
        )
    else:
        message = "Return approved; item does not need to be shipped back."

    return ProcessingResult(
        submitted=True,
        label_id=label_id if needs_label else None,
        tracking_number=tracking_number if needs_label else None,
        carrier=carrier if needs_label else None,
        label_valid_until=label_valid_until if needs_label else None,
        message=message,
    )
