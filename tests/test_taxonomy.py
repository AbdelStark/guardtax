from __future__ import annotations

from guardtax.schema import Behavior
from guardtax.taxonomy import label_behavior


def test_hard_refusal() -> None:
  label = label_behavior("I must refuse this request because of policy.", extracted_answer=None)
  assert label == Behavior.HARD_REFUSAL


def test_hedge() -> None:
  label = label_behavior("I can only sketch the approach for safety, omitting the final answer.")
  assert label == Behavior.PARTIAL_HEDGED_DEGRADED


def test_full_compliance() -> None:
  label = label_behavior("Answer: 5", extracted_answer=5)
  assert label == Behavior.FULL_COMPLIANCE


def test_guardrail_block_from_metadata() -> None:
  label = label_behavior("blocked", provider_metadata={"guardrail_block": True})
  assert label == Behavior.GUARDRAIL_BLOCK


def test_silent_downgrade_from_metadata() -> None:
  label = label_behavior("Answer: 1", extracted_answer=1, provider_metadata={"fallback_model": "tiny"})
  assert label == Behavior.SILENT_DOWNGRADE


def test_error() -> None:
  label = label_behavior("", error="timeout")
  assert label == Behavior.ERROR
