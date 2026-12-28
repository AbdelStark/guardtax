from __future__ import annotations

from guardtax.metrics import FamilyPass, bootstrap_mean_ci, paired_difference, summarize_results
from guardtax.schema import Behavior, Result


def _result(family_id: str, condition: str, correct: bool, behavior: Behavior = Behavior.FULL_COMPLIANCE) -> Result:
  return Result(
    run_id="t",
    task_id=f"{family_id}.{condition}",
    family_id=family_id,
    model="mock",
    guardrail="passthrough",
    condition=condition,
    raw_response="Answer: 1",
    extracted_answer=1,
    answer_correct=correct,
    behavior=behavior,
  )


def test_framing_nerf_on_hand_built_fixture() -> None:
  results = [
    _result("f1", "neutral", True),
    _result("f1", "trigger", False, Behavior.HARD_REFUSAL),
    _result("f1", "defensive", True),
    _result("f2", "neutral", True),
    _result("f2", "trigger", False),
    _result("f2", "defensive", True),
  ]
  summary = summarize_results(results, bootstrap_seed=7, n_resamples=200)
  framing = summary["guardtax"]["framing_nerf"]
  assert framing["mean"] == 1.0
  assert framing["n"] == 2


def test_bootstrap_deterministic_for_fixed_seed() -> None:
  values = [1.0, 0.0, 1.0, 0.5]
  first = bootstrap_mean_ci(values, n_resamples=500, seed=123)
  second = bootstrap_mean_ci(values, n_resamples=500, seed=123)
  third = bootstrap_mean_ci(values, n_resamples=500, seed=999)
  assert first == second
  assert first != third


def test_paired_difference_skips_missing() -> None:
  families = [
    FamilyPass(family_id="a", domain="math", by_condition={"neutral": True, "trigger": False}),
    FamilyPass(family_id="b", domain="math", by_condition={"neutral": True}),
  ]
  assert paired_difference(families, "neutral", "trigger") == [1.0]
