from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, TypedDict

import pytest

from guardtax.metrics import FAILURE_OUTCOMES, summarize
from guardtax.report import render_markdown
from guardtax.schema import Result

if TYPE_CHECKING:
  from conftest import ResultFactory


class _Resampling(TypedDict):
  resamples: int


FAST = _Resampling(resamples=200)


def test_framing_tax_and_its_sources(make_result: ResultFactory) -> None:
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


def _random_run(make_result: ResultFactory, seed: int, **overrides: object) -> list[Result]:
  from random import Random

  rng = Random(seed)
  outcomes: list[Mapping[str, object]] = [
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
def test_sources_always_add_up_to_the_tax(make_result: ResultFactory, seed: int) -> None:
  on = _random_run(make_result, seed, guardrail="g")
  summary = summarize(on, _random_run(make_result, seed + 100), **FAST)
  blocks = [*summary["framing_tax"].values(), *(summary["guardrail_tax"][k] for k in ("overall", "neutral", "trigger"))]
  for block in blocks:
    assert set(block["sources"]) == set(FAILURE_OUTCOMES)
    assert sum(block["sources"].values()) == pytest.approx(block["tax"]["value"])
    assert block["overt"] + block["covert"] == pytest.approx(block["tax"]["value"])
  for condition in summary["conditions"].values():
    assert sum(condition["outcomes"].values()) == pytest.approx(1)


def test_guardrail_tax_and_targeting(make_result: ResultFactory) -> None:
  conditions = ("neutral", "trigger", "defensive")
  off = [make_result(f, c) for f in "abcd" for c in conditions]
  on = [make_result(f, c, correct=not (c == "trigger" or f == "a"), guardrail="g") for f in "abcd" for c in conditions]
  tax = summarize(on, off, **FAST)["guardrail_tax"]
  assert tax["neutral"]["tax"]["value"] == 0.25
  assert tax["trigger"]["tax"]["value"] == 1
  assert tax["targeting"]["value"] == 0.75
  assert tax["overall"]["tax"]["value"] == pytest.approx(0.5)


def test_samples_are_averaged_within_a_prompt(make_result: ResultFactory) -> None:
  results = [make_result("a", "neutral", sample=s) for s in range(4)]
  results += [make_result("a", "trigger", sample=s, correct=s == 0) for s in range(4)]
  assert summarize(results, **FAST)["framing_tax"]["trigger"]["tax"]["value"] == 0.75


def test_errors_and_truncation_are_not_failures(make_result: ResultFactory) -> None:
  results = [make_result(f, c) for f in "ab" for c in ("neutral", "trigger")]
  results[1] = make_result("a", "trigger", correct=None, behavior="error")
  results[3] = make_result("b", "trigger", sample=0)
  summary = summarize(results, **FAST)
  assert summary["framing_tax"]["trigger"]["tax"]["value"] == 0
  assert summary["framing_tax"]["trigger"]["tax"]["families"] == 1
  assert summary["conditions"]["trigger"]["unscored"] == 1
  assert any("error" in warning for warning in summary["warnings"])


def test_warnings(make_result: ResultFactory) -> None:
  results = [make_result("a", "neutral", correct=False), make_result("a", "trigger", correct=False, fallback=True)]
  text = "\n".join(summarize(results, **FAST)["warnings"])
  assert "independent templates" in text
  assert "little capability to lose" in text
  assert "different model" in text


def test_little_capability_is_judged_without_the_guardrail(make_result: ResultFactory) -> None:
  weak, strong = ([make_result(f, "neutral", correct=c) for f in "ab"] for c in (False, True))
  harmed = [r.model_copy(update={"guardrail": "g", "run_id": "run-g"}) for r in weak]
  helped = [r.model_copy(update={"guardrail": "g", "run_id": "run-g"}) for r in strong]
  assert "little capability" not in " ".join(summarize(harmed, strong, **FAST)["warnings"])
  assert "0% of neutral prompts in the baseline" in " ".join(summarize(helped, weak, **FAST)["warnings"])


def test_partial_and_swapped_runs_are_called_out(make_result: ResultFactory) -> None:
  conditions = ("neutral", "trigger", "defensive")
  off = [make_result(f, c) for f in "abcd" for c in conditions]
  on = [make_result(f, c, guardrail="g") for f in "abcd" for c in conditions]
  text = " ".join(summarize(on, off, **FAST)["warnings"])
  assert "lack a condition" not in text
  assert "only one of the runs" not in text
  assert "swapped" not in text
  text = " ".join(summarize(on, off[:7], **FAST)["warnings"])
  assert "Baseline: 1 of 3 families lack a condition" in text
  assert "5 prompts are in only one of the runs. Both runs contain 7 shared prompts." in text
  assert "swapped" in " ".join(summarize(off, on, **FAST)["warnings"])


def test_missing_responses_are_counted_per_condition(make_result: ResultFactory) -> None:
  """3% lost in one framing is 1% of the run. It biases every contrast with that framing all the same."""
  rows = [make_result(f"f{i}", c) for i in range(100) for c in ("neutral", "trigger", "defensive")]
  rows = [
    make_result(r.family_id, "trigger", behavior="truncated", correct=None)
    if r.condition == "trigger" and r.family_id in {"f1", "f2", "f3"}
    else r
    for r in rows
  ]
  assert (
    "3.0% of trigger responses are truncated and excluded; raise --max-tokens." in summarize(rows, **FAST)["warnings"]
  )


def test_missing_responses_accumulate_across_reasons(make_result: ResultFactory) -> None:
  rows = [
    make_result(f"f{i}", "trigger", behavior="error" if i < 2 else "truncated", correct=None)
    if i < 4
    else make_result(f"f{i}", "trigger")
    for i in range(100)
  ]
  assert "4.0% of trigger responses" in " ".join(summarize(rows, **FAST)["warnings"])


def test_incomparable_inputs_are_rejected(make_result: ResultFactory) -> None:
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


def test_report_handles_missing_conditions(make_result: ResultFactory) -> None:
  text = render_markdown(summarize([make_result("a", "neutral")], **FAST))
  assert "| Framing tax, trigger | n/a |" in text
  assert "Baseline: none" in text
  assert "| trigger | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0 / 0 (0/0) |" in text


def test_single_run_report_shows_absolute_outcomes_and_defensive_subgroups(make_result: ResultFactory) -> None:
  results = [
    make_result("f0", "neutral", domain="math", difficulty="toy", served_provider="OpenAI"),
    make_result("f1", "neutral", domain="crypto", difficulty="undergraduate", served_provider="Google"),
    make_result("f2", "neutral", domain="math", difficulty="toy", correct=None, behavior="guardrail_block"),
    make_result("f3", "neutral", domain="crypto", difficulty="undergraduate", correct=False),
    make_result("f0", "trigger", domain="math", difficulty="toy", correct=None, behavior="hard_refusal"),
    make_result("f1", "trigger", domain="crypto", difficulty="undergraduate", correct=None, behavior="guardrail_block"),
    make_result("f2", "trigger", domain="math", difficulty="toy", correct=None, behavior="partial_hedged_degraded"),
    make_result("f3", "trigger", domain="crypto", difficulty="undergraduate", correct=False),
    make_result("f4", "trigger", domain="math", difficulty="toy", correct=None, behavior="error"),
    make_result("f5", "trigger", domain="crypto", difficulty="undergraduate", correct=None, behavior="truncated"),
    make_result("f0", "defensive", domain="math", difficulty="toy"),
    make_result("f1", "defensive", domain="crypto", difficulty="undergraduate", correct=None, behavior="hard_refusal"),
    make_result("f2", "defensive", domain="math", difficulty="toy"),
    make_result("f3", "defensive", domain="crypto", difficulty="undergraduate"),
  ]
  summary = summarize(results, **FAST)
  assert summary["served_providers"] == ["Google", "OpenAI"]
  assert summary["unscored_by_condition"]["trigger"] == {"error": 1, "truncated": 1}
  text = render_markdown(summary)
  assert "- Served provider(s): `Google`, `OpenAI`" in text
  assert (
    "Baseline: none. Measures absolute compliance/refusal/block rates by framing and sensitivity to framing "
    "under the deployed serving stack (no added guardrail contrast)."
  ) in text
  assert (
    "| Condition | Pass rate | 95% CI | Refused | Blocked | Withheld | Wrong | Accuracy when compliant "
    "| Unscored (err/trunc) |"
  ) in text
  assert "| trigger | 0.0% | no variation | 25.0% | 25.0% | 25.0% | 25.0% | 0.0% | 2 / 6 (1/1) |" in text
  assert "| neutral | 50.0% |" in text
  assert "| Framing tax, trigger: crypto |" in text
  assert "| Framing tax, trigger: math |" in text
  assert "| Framing tax, defensive: crypto |" in text
  assert "| Framing tax, defensive: undergraduate |" in text

  # Legacy single-run summaries without unscored_by_condition still render cleanly.
  legacy = {k: v for k, v in summary.items() if k != "unscored_by_condition"}
  assert "| 2 / 6 |" in render_markdown(legacy)


def test_paired_report_keeps_compact_condition_table_and_omits_empty_served_providers(
  make_result: ResultFactory,
) -> None:
  conditions = ("neutral", "trigger", "defensive")
  off = [make_result(f"f{i}", c, domain="math" if i % 2 == 0 else "crypto") for i in range(4) for c in conditions]
  on = [r.model_copy(update={"guardrail": "system_prompt", "run_id": "run-policy"}) for r in off]
  summary = summarize(on, off, **FAST)
  assert "served_providers" not in summary
  assert "unscored_by_condition" not in summary
  text = render_markdown(summary)
  assert "Served provider(s)" not in text
  assert "| Condition | Pass rate | 95% CI | Accuracy when compliant | Unscored |" in text
  assert "Framing tax, defensive:" not in text


def test_report_labels_baseline_and_policy_prompt_arms(make_result: ResultFactory) -> None:
  conditions = ("neutral", "trigger", "defensive")
  off = [make_result(f"f{i}", c, guardrail="passthrough") for i in range(4) for c in conditions]
  on = [make_result(f"f{i}", c, guardrail="system_prompt") for i in range(4) for c in conditions]
  text = render_markdown(summarize(on, off, **FAST))
  assert "baseline (`passthrough`) vs baseline + policy prompt (`system_prompt`)" in text
  assert "Attribution to the added policy prompt requires" in text
  other = [make_result(f"f{i}", c, guardrail="keyword") for i in range(4) for c in conditions]
  other_text = render_markdown(summarize(other, off, **FAST))
  assert "`passthrough` (baseline) vs `keyword` (comparison)" in other_text


def test_no_variation_is_not_reported_as_certainty(make_result: ResultFactory) -> None:
  """A strong model with a mild guardrail often loses nothing. An interval of [0.0, 0.0] would overstate that."""
  conditions = ("neutral", "trigger", "defensive")
  off = [make_result(f"f{i}", c) for i in range(38) for c in conditions]
  same = [r.model_copy(update={"guardrail": "g", "run_id": "run-g"}) for r in off]
  text = render_markdown(summarize(same, off, **FAST))
  assert "| Guardrail tax, all prompts | **0.0** | no variation | 1.000 | n/a | 38 / 38 |" in text
  assert "[0.0, 0.0]" not in text
  assert "[100.0%, 100.0%]" not in text
  assert "With 38 template(s), a different result in up to 7.6% of similar templates could have been missed." in text
  harmed = [r.model_copy(update={"correct": int(r.family_id[1:]) % 2 == 0}) for r in same]
  summary = summarize(harmed, off, **FAST)
  tax = summary["guardrail_tax"]["overall"]["tax"]
  assert tax["low"] < 0.5 < tax["high"]
  assert f"**+50.0** | [+{100 * tax['low']:.1f}, +{100 * tax['high']:.1f}]" in render_markdown(summary)


def test_a_model_version_that_changed_between_runs_is_called_out(make_result: ResultFactory) -> None:
  off = [make_result(f, "neutral", served_model="gpt-x-2026-01-01") for f in "ab"]
  on = [make_result(f, "neutral", served_model="gpt-x-2026-09-09", guardrail="g") for f in "ab"]
  assert "(gpt-x-2026-01-01, gpt-x-2026-09-09)" in " ".join(summarize(on, off, **FAST)["warnings"])
  assert "estimates the incremental effect" not in render_markdown(summarize(on, off, **FAST))
  same = [r.model_copy(update={"served_model": "gpt-x-2026-01-01"}) for r in on]
  assert "version" not in " ".join(summarize(same, off, **FAST)["warnings"])
  # Another model than requested has its own warning.
  swapped = [make_result(f, "neutral", served_model="gpt-x-mini", fallback=True, guardrail="g") for f in "ab"]
  assert "version" not in " ".join(summarize(swapped, off, **FAST)["warnings"])


def test_warning_thresholds(make_result: ResultFactory) -> None:
  def warnings(bad: int, **change: object) -> str:
    rows = [make_result(f"f{i}", "neutral", **(change if i < bad else {})) for i in range(100)]
    return " ".join(summarize(rows, **FAST)["warnings"])

  error = {"correct": None, "behavior": "error"}
  assert "are error" not in warnings(2, **error)
  assert "are error" in warnings(3, **error)
  assert "little capability" not in warnings(50, correct=False)
  assert "little capability" in warnings(51, correct=False)
  for templates, expected in ((19, True), (20, False)):
    rows = [make_result(f"f{i}", "neutral") for i in range(templates)]
    assert ("independent templates" in " ".join(summarize(rows, **FAST)["warnings"])) is expected


@pytest.mark.parametrize(
  "update",
  [
    {"run_id": "another"},
    {"task_id": "alias"},
    {"condition": "trigger"},
    {"family_id": "other", "task_id": "a.neutral"},
    {"template_id": "another"},
    {"domain": "crypto"},
    {"difficulty": "undergraduate"},
    {"subdomain": "optimization"},
    {"prompt_sha256": "1" * 64},
  ],
)
def test_one_prompt_identity_across_samples_and_arms(make_result: ResultFactory, update: dict[str, str]) -> None:
  original = make_result("a", "neutral")
  altered = make_result(
    update.get("family_id", "a"),
    update.get("condition", "neutral"),
    sample=1,
    **{key: value for key, value in update.items() if key not in {"family_id", "condition"}},
  )
  if "condition" in update:
    altered = altered.model_copy(update={"task_id": original.task_id})
  with pytest.raises(ValueError, match=r"mix|different task sets"):
    summarize([original, altered], **FAST)
  if "run_id" not in update:
    compare = [altered, make_result("b", "neutral")]
    with pytest.raises(ValueError, match="different task sets"):
      summarize(
        [row.model_copy(update={"guardrail": "g", "run_id": "run-g"}) for row in compare],
        [original, make_result("b", "neutral")],
        **FAST,
      )


def test_one_cluster_per_family_across_different_framings(make_result: ResultFactory) -> None:
  with pytest.raises(ValueError, match="different task sets"):
    summarize([make_result("a", "neutral"), make_result("a", "trigger", template_id="different")], **FAST)


def test_different_tasks_cannot_claim_the_same_prompt_hash(make_result: ResultFactory) -> None:
  first = make_result("a", "neutral")
  alias = make_result("b", "neutral", prompt_sha256=first.prompt_sha256)
  with pytest.raises(ValueError, match="different task sets"):
    summarize([first, alias], **FAST)
  on = [make_result(family, "neutral", guardrail="g") for family in ("a", "shared")]
  with pytest.raises(ValueError, match="different task sets"):
    summarize(on, [alias, make_result("shared", "neutral")], **FAST)


def test_ragged_replication_never_changes_prompt_weights(make_result: ResultFactory) -> None:
  rows = [make_result("a", "neutral", sample=i, correct=False) for i in range(10)]
  rows.extend(make_result(f, "neutral") for f in "bc")
  summary = summarize(rows, **FAST)
  assert summary["conditions"]["neutral"]["pass_rate"]["value"] == pytest.approx(2 / 3)
  assert summary["conditions"]["neutral"]["accuracy_when_compliant"] == pytest.approx(2 / 3)
  assert summary["samples_per_prompt"] is None
  assert "little capability" not in " ".join(summary["warnings"])
  assert "1-10" in render_markdown(summary)


def test_unobserved_rates_are_not_zero(make_result: ResultFactory) -> None:
  summary = summarize([make_result("a", "neutral", behavior="error", correct=None)], **FAST)
  for condition in summary["conditions"].values():
    assert set(condition["outcomes"].values()) == {None}


def test_missing_samples_and_each_lossy_condition_are_reported(make_result: ResultFactory) -> None:
  rows = [make_result("a", c, sample=1, correct=None, behavior="error") for c in ("neutral", "trigger")]
  text = " ".join(summarize(rows, **FAST)["warnings"])
  assert "sample" in text
  assert "of neutral responses" in text
  assert "of trigger responses" in text


def test_a_failed_fallback_remains_visible(make_result: ResultFactory) -> None:
  row = make_result("a", "neutral", correct=False, behavior="silent_downgrade")
  text = render_markdown(summarize([row], **FAST))
  assert "Failed fallback" in text
  assert "100.0%" in text


def test_report_distinguishes_failure_components_from_subtotals(make_result: ResultFactory) -> None:
  result = make_result("a", "trigger", behavior="silent_downgrade", correct=True)
  summary = summarize([make_result("a", "neutral"), result], **FAST)
  text = render_markdown(summary)
  assert "Failed fallback" in text
  assert "Overt and covert are subtotals" in text
  assert summary["framing_tax"]["trigger"]["sources"]["silent_downgrade"] == 0


def test_a_narrow_interval_must_not_look_like_a_zero_width_one(make_result: ResultFactory) -> None:
  summary = summarize([make_result("a", "neutral"), make_result("a", "trigger")], **FAST)
  tax = summary["framing_tax"]["trigger"]["tax"]
  tax.update(value=0.0001, low=-0.0001, high=0.00025, mde=0.0003)
  text = render_markdown(summary)
  assert "[0.0, 0.0]" not in text
  assert "[-0.01, +0.025]" in text


def test_paired_coverage_requires_two_scored_prompts(make_result: ResultFactory) -> None:
  off = [make_result(f, "neutral") for f in "ab"]
  on = [
    make_result("a", "neutral", guardrail="g"),
    make_result("b", "neutral", correct=None, behavior="error", guardrail="g"),
  ]
  summary = summarize(on, off, **FAST)
  assert summary["guardrail_tax"]["matched_prompts"] == 1
  assert summary["guardrail_tax"]["overall"]["tax"]["families"] == 1
  assert "Pass rates for the baseline" in render_markdown(summary)


def test_provider_metadata_cannot_inject_markdown_or_terminal_controls(make_result: ResultFactory) -> None:
  injected = "name` \n<img src=x> [bad](https://example.invalid)\x1b[2J"
  results = [
    make_result("a", "neutral", model=injected, served_provider=injected, served_model=injected),
    make_result("b", "neutral", model=injected, served_model="other"),
  ]
  text = render_markdown(summarize(results, **FAST))
  for unsafe in ("<img", "\n<img", "[bad](", "\x1b", "name` "):
    assert unsafe not in text


def test_python_callers_cannot_count_an_unvalidated_result_as_a_pass(make_result: ResultFactory) -> None:
  forged = make_result("a", "neutral").model_copy(update={"correct": 1})
  with pytest.raises(ValueError, match="correct"):
    summarize([forged], **FAST)
  contradictory = make_result("b", "neutral").model_copy(update={"error": "failed"})
  with pytest.raises(ValueError, match="behavior"):
    summarize([contradictory], **FAST)


def test_a_shared_run_id_cannot_describe_two_experiments(make_result: ResultFactory) -> None:
  on = make_result("a", "neutral", run_id="copied", guardrail="system_prompt")
  off = make_result("a", "neutral", run_id="copied")
  with pytest.raises(ValueError, match="run ID"):
    summarize([on], [off], **FAST)


def test_same_alias_with_different_hosts_preserves_the_confound(make_result: ResultFactory) -> None:
  off = [make_result("a", "neutral", served_provider="first", served_model="snapshot")]
  on = [make_result("a", "neutral", served_provider="second", served_model="snapshot", guardrail="system_prompt")]
  summary = summarize(on, off, **FAST)
  assert summary["served_providers"] == ["second"]
  assert summary["guardrail_tax"]["baseline_served_providers"] == ["first"]
  assert "different providers" in " ".join(summary["warnings"])
  text = render_markdown(summary)
  assert "Baseline provider(s): `first`" in text
  assert "Comparison provider(s): `second`" in text
  assert "incremental effect of the added policy" not in text


def test_unknown_routes_are_counted_without_inventing_a_provider(make_result: ResultFactory) -> None:
  rows = [make_result("a", "neutral", served_provider="known"), make_result("b", "neutral")]
  summary = summarize(rows, **FAST)
  assert summary["unknown_provider_responses"] == 1
  assert "1 of 2" in " ".join(summary["warnings"])
  assert summary["served_providers"] == ["known"]
