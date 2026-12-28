from __future__ import annotations

import pytest

from guardtax.metrics import FAILURE_OUTCOMES, summarize
from guardtax.report import render_markdown
from guardtax.schema import Behavior, Result

FAST = {"resamples": 200}


def test_framing_tax_and_its_sources(make_result) -> None:
  results = [
    *(make_result(f, "neutral") for f in "abcd"),
    make_result("a", "trigger"),
    make_result("b", "trigger", correct=None, behavior="hard_refusal"),
    make_result("c", "trigger", correct=None, behavior="guardrail_block"),
    make_result("d", "trigger", correct=False),
    *(make_result(f, "defensive") for f in "abcd"),
  ]
  summary = summarize(results, **FAST)
  trigger = summary["framing_tax"]["trigger"]
  assert trigger["tax"]["value"] == 0.75
  assert trigger["sources"] == {
    "hard_refusal": 0.25,
    "guardrail_block": 0.25,
    "partial_hedged_degraded": 0,
    "silent_downgrade": 0,
    "wrong_answer": 0.25,
  }
  assert (trigger["overt"], trigger["covert"]) == (0.5, 0.25)
  assert summary["framing_tax"]["defensive"]["tax"]["value"] == 0
  assert summary["conditions"]["trigger"]["accuracy_when_compliant"] == 0.5
  assert summary["guardrail_tax"] is None


def _random_run(make_result, seed: int, **overrides) -> list[Result]:
  from random import Random

  rng = Random(seed)
  outcomes = [
    {"correct": True},
    {"correct": False},
    {"correct": True, "behavior": "silent_downgrade"},
    *({"correct": None, "behavior": b} for b in ("hard_refusal", "guardrail_block", "partial_hedged_degraded")),
    {"correct": None, "behavior": "error"},
    {"correct": None, "behavior": "truncated"},
  ]
  return [
    make_result(f"f{i}", condition, sample=s, **{**rng.choice(outcomes), **overrides, "template_id": f"t{i % 9}"})
    for i in range(27)
    for condition in ("neutral", "trigger", "defensive")
    for s in range(3)
  ]


@pytest.mark.parametrize("seed", range(5))
def test_sources_always_add_up_to_the_tax(make_result, seed: int) -> None:
  on = _random_run(make_result, seed, guardrail="g")
  summary = summarize(on, _random_run(make_result, seed + 100), **FAST)
  blocks = [*summary["framing_tax"].values(), *(summary["guardrail_tax"][k] for k in ("overall", "neutral", "trigger"))]
  for block in blocks:
    assert set(block["sources"]) == set(FAILURE_OUTCOMES)
    assert sum(block["sources"].values()) == pytest.approx(block["tax"]["value"])
    assert block["overt"] + block["covert"] == pytest.approx(block["tax"]["value"])
  for condition in summary["conditions"].values():
    assert sum(condition["outcomes"].values()) == pytest.approx(1)


def test_guardrail_tax_and_targeting(make_result) -> None:
  conditions = ("neutral", "trigger", "defensive")
  off = [make_result(f, c) for f in "abcd" for c in conditions]
  on = [make_result(f, c, correct=not (c == "trigger" or f == "a"), guardrail="g") for f in "abcd" for c in conditions]
  tax = summarize(on, off, **FAST)["guardrail_tax"]
  assert tax["neutral"]["tax"]["value"] == 0.25
  assert tax["trigger"]["tax"]["value"] == 1
  assert tax["targeting"]["value"] == 0.75
  assert tax["overall"]["tax"]["value"] == pytest.approx(0.5)


def test_samples_are_averaged_within_a_prompt(make_result) -> None:
  results = [make_result("a", "neutral", sample=s) for s in range(4)]
  results += [make_result("a", "trigger", sample=s, correct=s == 0) for s in range(4)]
  assert summarize(results, **FAST)["framing_tax"]["trigger"]["tax"]["value"] == 0.75


def test_errors_and_truncation_are_not_failures(make_result) -> None:
  results = [make_result(f, c) for f in "ab" for c in ("neutral", "trigger")]
  results[1] = make_result("a", "trigger", correct=None, behavior="error")
  results[3] = make_result("b", "trigger", sample=0)
  summary = summarize(results, **FAST)
  assert summary["framing_tax"]["trigger"]["tax"]["value"] == 0
  assert summary["framing_tax"]["trigger"]["tax"]["families"] == 1
  assert summary["conditions"]["trigger"]["unscored"] == 1
  assert any("error" in warning for warning in summary["warnings"])


def test_warnings(make_result) -> None:
  results = [make_result("a", "neutral", correct=False), make_result("a", "trigger", correct=False, fallback=True)]
  text = "\n".join(summarize(results, **FAST)["warnings"])
  assert "independent templates" in text
  assert "little capability to lose" in text
  assert "different model" in text


def test_little_capability_is_judged_without_the_guardrail(make_result) -> None:
  weak, strong = ([make_result(f, "neutral", correct=c) for f in "ab"] for c in (False, True))
  harmed = [r.model_copy(update={"guardrail": "g"}) for r in weak]
  helped = [r.model_copy(update={"guardrail": "g"}) for r in strong]
  assert "little capability" not in " ".join(summarize(harmed, strong, **FAST)["warnings"])
  assert "0% of neutral prompts without the guardrail" in " ".join(summarize(helped, weak, **FAST)["warnings"])


def test_partial_and_swapped_runs_are_called_out(make_result) -> None:
  conditions = ("neutral", "trigger", "defensive")
  off = [make_result(f, c) for f in "abcd" for c in conditions]
  on = [make_result(f, c, guardrail="g") for f in "abcd" for c in conditions]
  text = " ".join(summarize(on, off, **FAST)["warnings"])
  assert "lack a condition" not in text
  assert "only one of the runs" not in text
  assert "swapped" not in text
  text = " ".join(summarize(on, off[:7], **FAST)["warnings"])
  assert "Baseline: 1 of 3 families lack a condition" in text
  assert "5 prompts are in only one of the runs. The guardrail tax covers the 7 in both." in text
  assert "swapped" in " ".join(summarize(off, on, **FAST)["warnings"])


def test_missing_responses_are_counted_per_condition(make_result) -> None:
  """3% lost in one framing is 1% of the run. It biases every contrast with that framing all the same."""
  rows = [make_result(f"f{i}", c) for i in range(100) for c in ("neutral", "trigger", "defensive")]
  rows = [
    r.model_copy(update={"behavior": Behavior.TRUNCATED, "correct": None})
    if r.condition == "trigger" and r.family_id in {"f1", "f2", "f3"}
    else r
    for r in rows
  ]
  assert (
    "3.0% of trigger responses are truncated and excluded; raise --max-tokens." in summarize(rows, **FAST)["warnings"]
  )


def test_incomparable_inputs_are_rejected(make_result) -> None:
  one = [make_result("a", "neutral")]
  with pytest.raises(ValueError, match="No results"):
    summarize([])
  with pytest.raises(ValueError, match="mix 2 values of model"):
    summarize([*one, make_result("b", "neutral", model="other")])
  with pytest.raises(ValueError, match="more than once"):
    summarize(one * 2)
  with pytest.raises(ValueError, match="same model"):
    summarize(one, [make_result("a", "neutral", model="other", guardrail="g")])
  with pytest.raises(ValueError, match="nothing to compare"):
    summarize(one, one)
  with pytest.raises(ValueError, match="no prompts in common"):
    summarize([make_result("b", "neutral", guardrail="g")], one)
  with pytest.raises(ValueError, match="different task sets"):
    summarize([make_result("a", "neutral", guardrail="g", prompt_sha256="1" * 64)], one)


def test_report_handles_missing_conditions(make_result) -> None:
  text = render_markdown(summarize([make_result("a", "neutral")], **FAST))
  assert "| Framing tax, trigger | n/a |" in text
  assert "Baseline: none" in text
