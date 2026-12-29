from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
from random import Random
from statistics import mean
from typing import TYPE_CHECKING

import pytest

from guardtax.metrics import summarize
from guardtax.schema import Result

if TYPE_CHECKING:
  from conftest import ResultFactory


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 25])  # Seed 25 leaves no family eligible for targeting.
def test_paired_estimates_with_missing_and_uneven_samples(make_result: ResultFactory, seed: int) -> None:
  """Missing prompts change each contrast's eligible families, even when the outcome shares still add up."""
  rng = Random(seed)
  templates = {f"f{i}": name for i, name in enumerate("aaaaaabbbbccde")}
  conditions = ("neutral", "trigger", "defensive")
  outcomes = [
    ("full_compliance", True),
    ("full_compliance", False),
    ("hard_refusal", None),
    ("error", None),
    ("truncated", None),
  ]

  def arm(guardrail: str) -> tuple[list[Result], dict[tuple[str, str], Fraction]]:
    rows = []
    rates = {}
    for family, template in templates.items():
      for condition in conditions:
        samples = rng.choices(outcomes, k=rng.randrange(6))
        for sample, (behavior, correct) in enumerate(samples):
          rows.append(
            make_result(
              family,
              condition,
              template_id=template,
              guardrail=guardrail,
              sample=sample,
              behavior=behavior,
              correct=correct,
            )
          )
        scored = [correct for behavior, correct in samples if behavior not in ("error", "truncated")]
        if scored:
          rates[family, condition] = Fraction(scored.count(True), len(scored))
    return rows, rates

  def check(estimate: dict[str, object] | None, losses: dict[str, Fraction]) -> None:
    if not losses:
      assert estimate is None
      return
    assert estimate is not None
    assert estimate["families"] == len(losses)
    assert estimate["clusters"] == len({templates[f] for f in losses})
    assert estimate["value"] == pytest.approx(float(mean(losses.values())), abs=1e-12)

  baseline, off = arm("passthrough")
  results, on = arm("g")
  summary = summarize(results, baseline, resamples=100)
  tax = summary["guardrail_tax"]
  paired = off.keys() & on.keys()
  assert tax["matched_prompts"] == len(paired)
  losses: dict[str, dict[str, Fraction]] = defaultdict(dict)
  for family, condition in paired:
    losses[family][condition] = off[family, condition] - on[family, condition]
  for condition in conditions:
    check(tax[condition]["tax"], {f: loss[condition] for f, loss in losses.items() if condition in loss})
  check(tax["overall"]["tax"], {f: mean(loss.values()) for f, loss in losses.items()})
  check(
    tax["targeting"],
    {f: loss["trigger"] - loss["neutral"] for f, loss in losses.items() if "trigger" in loss and "neutral" in loss},
  )

  rng.shuffle(results)
  rng.shuffle(baseline)
  assert summarize(results, baseline, resamples=100) == summary
