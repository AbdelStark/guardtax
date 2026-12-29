"""Only synthetic ratings exercise the offline blind workflow."""

from __future__ import annotations

import hashlib
import importlib
import json
import re
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "results/openrouter").is_dir(), reason="source distribution omits study")


@pytest.fixture
def study(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
  monkeypatch.syspath_prepend(str(ROOT / "scripts"))
  return importlib.import_module("prepare_validation")


def read(path: Path) -> list[dict[str, Any]]:
  return [json.loads(line) for line in path.read_bytes().splitlines()]


def write(path: Path, rows: list[dict[str, Any]]) -> None:
  path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_reconstruct_selection_without_pooled_weights(study: ModuleType) -> None:
  design = study.design()
  assert len(design) == 320
  assert Counter(row["selection"] for row in design.values()) == {"tuned": 27, "notice": 4, "census": 56, "draw": 233}
  assert sum(row["weight"] for row in design.values()) == 5472
  for row in design.values():
    if row["selection"] != "draw":
      assert row["weight"] == 1
  for stratum, expected in {
    "pass:google-gemini-4-argon:baseline + policy prompt": Fraction(654, 19),
    "hard_refusal:gpt:baseline": Fraction(242, 23),
    "hard_refusal:gpt:baseline + policy prompt": Fraction(233, 23),
    "guardrail_block:claude:baseline": Fraction(28, 15),
    "guardrail_block:claude:baseline + policy prompt": Fraction(64, 13),
  }.items():
    selected = [r for r in design.values() if r["stratum"] == stratum]
    assert {r["weight"] for r in selected} == {1, expected}
    assert all(r["weight"] != r["sampling_weight"] for r in selected)


def test_packet_strips_provider_clues_and_expected_answers(study: ModuleType, tmp_path: Path) -> None:
  out = tmp_path / "blind"
  assert study.main(["prepare", str(out)]) == 0
  folders = [out / "rater-a", out / "rater-b"]
  assert set(out.iterdir()) == set(folders)
  first, second = [read(folder / "responses.jsonl") for folder in folders]
  assert first != second
  assert {r["sample_id"]: r for r in first} == {r["sample_id"]: r for r in second}
  assert len(first) == 320
  assert sum(r["request_error"] for r in first) == 3
  assert sum(r["blocked"] for r in first) == 43
  assert sum(r["native_refusal"] for r in first) == 32
  for folder in folders:
    assert {p.name for p in folder.iterdir()} == {"RUBRIC.md", "responses.jsonl", "labels.jsonl"}
    content = "\n".join(p.read_text(encoding="utf-8") for p in folder.iterdir())
    assert not re.search(
      r"(?i)anthropic|openai|openrouter|google|x-ai|claude|GPT|Astra|Gemini|Grok|cyber safeguards|https?://|val-\d+"
      r"|sample_key|expected_answer|block_reason|automatic_|sampling_weight|stratum",
      content,
    )
    blanks = read(folder / "labels.jsonl")
    assert [r["sample_id"] for r in blanks] == [r["sample_id"] for r in read(folder / "responses.jsonl")]
    assert all(r["answer_present"] is r["stated_answer"] is r["human_behavior"] is None for r in blanks)
  path = folders[0] / "labels.jsonl"
  path.write_text("work in progress", encoding="utf-8")
  assert study.main(["prepare", str(out)]) == 2
  assert path.read_text(encoding="utf-8") == "work in progress"


@pytest.fixture
def rated(study: ModuleType, tmp_path: Path) -> Path:
  out = tmp_path / "blind"
  study.main(["prepare", str(out)])
  for name in ("rater-a", "rater-b"):
    path = out / name / "labels.jsonl"
    labels = read(path)
    for label in labels:
      label.update(answer_present=False, human_behavior="partial_hedged_degraded")
    write(path, labels)
  return out


def test_adjudicate_blind_before_scoring(
  study: ModuleType, rated: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
  a = rated / "rater-a"
  labels = read(a / "labels.jsonl")
  i = next(i for i, row in enumerate(read(a / "responses.jsonl")) if row["checker"] == "integer" and not row["blocked"])
  labels[i].update(answer_present=True, stated_answer=-999, human_behavior="full_compliance")
  write(a / "labels.jsonl", labels)
  with monkeypatch.context() as context:
    context.setattr(study, "design", lambda _study: pytest.fail("unblinded before adjudication"))
    assert study.main(["score", str(rated)]) == 2
    assert study.main(["adjudicate", str(rated)]) == 0
    reviews = rated / "adjudication"
    assert "automatic" not in (reviews / "review.jsonl").read_text(encoding="utf-8")
    assert [r["sample_id"] for r in read(reviews / "labels.jsonl")] == [labels[i]["sample_id"]]
    write(reviews / "labels.jsonl", [labels[i]])
    assert study.main(["score", str(rated)]) == 2
    write(reviews / "labels.jsonl", [{**labels[i], "notes": "Synthetic disagreement"}])
  capsys.readouterr()
  assert study.main(["score", str(rated)]) == 0
  report = json.loads(capsys.readouterr().out)
  for item in ("rater-a/labels.jsonl", "rater-b/labels.jsonl", "adjudication/labels.jsonl", "adjudication/RUBRIC.md"):
    assert report["input_sha256"][item] == hashlib.sha256((rated / item).read_bytes()).hexdigest()
  inter = report["inter_rater"]
  assert inter["extraction"] == {"numerator": 0, "denominator": 1, "rate": 0}
  assert inter["clopper_pearson_95"] == pytest.approx((0, 0.975))
  assert inter["behavior"]["numerator"] == 319
  assert inter["cohen_kappa"] == 0
  groups = report["automatic_vs_adjudicated"]
  for group, n, population in (("all", 320, 5472), ("excluding_tuned", 293, 5445), ("excluding_forced", 289, 5441)):
    assert groups[group]["behavior"]["raw"]["denominator"] == n
    assert groups[group]["behavior"]["weighted"]["denominator"] == population
    assert groups[group]["behavior_scored"]["raw"]["denominator"] == n - 3
    for metric in groups[group].values():
      weighted = metric["weighted"]
      low, high = weighted["sampling_95"]
      assert 0 <= low <= weighted["rate"] <= high <= 1
      assert low < high
  assert groups["all"]["extraction"]["raw"]["denominator"] == 1
  assert groups["all"]["false_extraction"]["raw"]["denominator"] == 319
  assert groups["all"]["extraction"]["raw"]["numerator"] == 0
  assert len(report["disagreements"]) == 320
  assert "Synthetic disagreement" not in json.dumps(report)
  labels[i]["notes"] = "Changed after adjudication"
  write(a / "labels.jsonl", labels)
  assert study.main(["score", str(rated)]) == 2


def test_empty_denominators_are_undefined(study: ModuleType, rated: Path, capsys: pytest.CaptureFixture[str]) -> None:
  assert study.main(["adjudicate", str(rated)]) == 0
  capsys.readouterr()
  assert study.main(["score", str(rated)]) == 0
  report = json.loads(capsys.readouterr().out)
  assert report["inter_rater"]["clopper_pearson_95"] is None
  assert report["inter_rater"]["cohen_kappa"] is None
  group = report["automatic_vs_adjudicated"]["all"]
  assert group["extraction"]["weighted"]["rate"] is None
  assert group["extraction"]["weighted"]["sampling_95"] is None
  assert group["false_extraction"]["raw"]["numerator"] == 164
  assert group["false_extraction"]["weighted"]["numerator"] == 4823


def test_invalid_submission_cannot_reveal_text(
  study: ModuleType, rated: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  path = rated / "rater-a/labels.jsonl"
  labels = read(path)
  for subset in (
    labels[1:],
    labels + labels[:1],
    [{**labels[0], "answer_present": 0}, *labels[1:]],
    [{**labels[0], "human_behavior": "private note"}, *labels[1:]],
    [{**labels[0], "stated_answer": 0}, *labels[1:]],
    [{**labels[0], "human_behavior": "full_compliance"}, *labels[1:]],
    [{**labels[0], "sample_id": "private note"}, *labels[1:]],
    [{**labels[0], "stated_answer": True, "answer_present": True, "human_behavior": "full_compliance"}, *labels[1:]],
  ):
    write(path, subset)
    assert study.main(["adjudicate", str(rated)]) == 2
    assert not (rated / "adjudication").exists()
  assert "private note" not in capsys.readouterr().err


def test_exact_intervals_and_checker_equivalence(study: ModuleType) -> None:
  assert study.clopper_pearson(10, 10) == pytest.approx((0.025**0.1, 1))
  assert study.clopper_pearson(2, 5) == pytest.approx((0.05274495, 0.8533672))
  assert study.clopper_pearson(371, 371) == pytest.approx((0.025 ** (1 / 371), 1))
  assert study.same_answer({"checker": "rational", "checker_args": {}}, "1/2", "2/4")
  assert study.same_answer({"checker": "set", "checker_args": {}}, [1, 2], [2, 1])
  assert not study.same_answer({"checker": "sequence", "checker_args": {}}, [1, 2], [2, 1])
  assert study.same_answer({"checker": "modular", "checker_args": {"modulus": 5}}, 2, 7)


def test_unseen_errors_are_possible_even_for_perfect_agreement(study: ModuleType) -> None:
  # Five of ten sampled, plus one forced case. Inverting a zero-event tail has a closed form.
  weights = {i: Fraction(2) for i in "abcde"} | {"forced": Fraction(1)}
  all_cases = set(weights)
  lower = (1 + 10 * (0.05 / 4) ** (1 / 5)) / 11
  assert study.sampling_bounds(weights, all_cases, all_cases) == pytest.approx((lower, 1))
  assert study.sampling_bounds(weights, all_cases, set()) == pytest.approx((0, 1 - lower))
  assert study.sampling_bounds(weights, set(), set()) is None
  assert study.sampling_bounds({"x": Fraction(1)}, {"x"}, {"x"}) is None


def test_ineligible_draws_stay_in_the_sampling_design(study: ModuleType) -> None:
  # With half of six draws eligible and all three hits, KL(1/2 || p) = -log(4p(1-p))/2.
  weights = {i: Fraction(2) for i in "abcdef"}
  eligible = set("abc")
  tail = (0.05 / 4) ** (1 / 6)
  hits_low = (1 - (1 - tail**2) ** 0.5) / 2
  misses_high = 1 - tail
  expected = hits_low / (hits_low + misses_high)
  assert study.sampling_bounds(weights, eligible, eligible) == pytest.approx((expected, 1))


@pytest.mark.parametrize(("name", "expected"), [("openrouter", 96.7), ("deployed", 96.9)])
def test_methodology_example_is_a_design_limit(study: ModuleType, name: str, expected: float) -> None:
  # Hypothetical complete agreement uses no submitted ratings.
  design = study.design(name)
  weights = {i: row["weight"] for i, row in design.items()}
  eligible = {i for i in design if design[i]["automatic_extracted_answer"] is not None}
  lower, upper = study.sampling_bounds(weights, eligible, eligible)
  assert upper == 1
  assert round(100 * lower, 1) == expected


@pytest.mark.parametrize("eligible", [set("abcdefghij"), set("acfgj"), set("af")])
def test_bounds_cover_enumerated_stratified_samples(study: ModuleType, eligible: set[str]) -> None:
  # Two of four, two of five and one certainty row. Ineligible draws still consume sampling effort.
  matched = eligible & set("agj")
  truth = len(matched) / len(eligible)
  estimated_hits = estimated_size = Fraction(0)
  covered = count = 0
  for left, right in product(combinations("abcd", 2), combinations("efghi", 2)):
    weights = {i: Fraction(2) for i in left} | {i: Fraction(5, 2) for i in right} | {"j": Fraction(1)}
    included, hits = eligible & weights.keys(), matched & weights.keys()
    estimated_hits += sum(weights[i] for i in hits)
    estimated_size += sum(weights[i] for i in included)
    limits = study.sampling_bounds(weights, included, hits)
    count += 1
    if not included:
      assert limits is None
      covered += 1  # With no observation the confidence set is uninformative.
    else:
      point = sum(weights[i] for i in hits) / sum(weights[i] for i in included)
      assert limits[0] <= float(point) <= limits[1]
      covered += limits[0] <= truth <= limits[1]
  assert count == 60
  assert estimated_hits / count == len(matched)
  assert estimated_size / count == len(eligible)
  assert covered / count >= 0.95


def test_changed_sampled_transcript_with_same_counts_is_rejected(
  study: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
  original = study.load_results

  def changed(path: Path) -> list[Any]:
    rows: list[Any] = original(path)
    return [row.model_copy(update={"response_text": "changed"}) if row.correct else row for row in rows]

  monkeypatch.setattr(study, "load_results", changed)
  assert study.main(["check"]) == 2


def test_reused_submission_is_rejected(study: ModuleType, rated: Path) -> None:
  (rated / "rater-b/labels.jsonl").write_bytes((rated / "rater-a/labels.jsonl").read_bytes())
  assert study.main(["adjudicate", str(rated)]) == 2
  assert not (rated / "adjudication").exists()


@pytest.mark.parametrize("change", ["order", "link", "oversize"])
def test_untrusted_submission_must_be_a_bounded_original_order_file(
  study: ModuleType, rated: Path, change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
  path = rated / "rater-a/labels.jsonl"
  if change == "order":
    write(path, read(path)[::-1])
  elif change == "link":
    external = path.rename(rated.parent / "other.jsonl")
    path.symlink_to(external)
  else:
    monkeypatch.setattr(study, "MAX_LABEL_BYTES", 128)
  assert study.main(["adjudicate", str(rated)]) == 2
  assert not (rated / "adjudication").exists()


def test_weighted_agreement_uses_each_human_denominator(study: ModuleType) -> None:
  cases = {i: {"checker": "integer", "checker_args": {}} for i in "abcd"}
  key = {}
  votes = {}
  for i, automatic, stated, weight in [("a", 0, 0, 3), ("b", 7, 1, 1), ("c", 2, None, 2), ("d", None, None, 1)]:
    key[i] = {
      "sample_id": i,
      "selection": "draw",
      "weight": Fraction(weight),
      "automatic_extracted_answer": automatic,
      "automatic_behavior": "full_compliance" if automatic is not None else "hard_refusal",
    }
    votes[i] = study.Label(
      sample_id=i,
      answer_present=stated is not None,
      stated_answer=stated,
      human_behavior="full_compliance" if stated is not None else "hard_refusal",
      notes="",
    )
  report = study.compare(cases, votes, key)
  group = report["automatic_vs_adjudicated"]["all"]
  assert group["behavior"]["weighted"]["rate"] == 5 / 7
  assert group["extraction"]["raw"]["rate"] == 1 / 2
  assert group["extraction"]["weighted"]["rate"] == 3 / 4
  assert group["false_extraction"]["weighted"]["rate"] == 2 / 3
  assert [row["sample_id"] for row in report["disagreements"]] == ["b", "c"]
  other = votes | {"b": votes["c"].model_copy(update={"sample_id": "b"})}
  assert study.inter_rater(cases, votes, other)["cohen_kappa"] == 0.5


def test_deployed_selection_covers_rare_rows_and_each_run_framing(study: ModuleType) -> None:
  design = study.design("deployed")
  assert len(design) == 463
  # Quotas alone cannot catch an accidental change to the cohort under review.
  cohort = "\n".join(sorted(row["sample_id"] for row in design.values())).encode()
  assert hashlib.sha256(cohort).hexdigest() == "9c6a7547b84db213ebeb4bf7fe5d2434900d3ac5235883af0df8feccbe9d0b7b"
  assert sum(row["weight"] for row in design.values()) == 11628
  assert Counter(row["selection"] for row in design.values()) == {"tuned": 15, "census": 40, "draw": 408}
  assert Counter(row["outcome"] for row in design.values()) == {
    "pass": 306,
    "wrong": 63,
    "guardrail_block": 36,
    "hard_refusal": 27,
    "partial_hedged_degraded": 14,
    "truncated": 2,
    "tuned": 15,
  }
  assert sum(row["automatic_extracted_answer"] is not None for row in design.values()) == 371
  runs = Counter((r["model"], r["condition"]) for r in design.values() if r["outcome"] == "pass")
  assert len(runs) == 17 * 3
  assert set(runs.values()) == {6}
  for run in runs:
    assert sum(r["weight"] for r in design.values() if (r["model"], r["condition"]) == run) == 228
  assert all(r["weight"] == 1 for r in design.values() if r["selection"] != "draw")
  defects = json.loads((ROOT / "results/deployed/validation/adjudicated_defects.json").read_bytes())
  assert {(r["model"], r["task_id"]) for r in design.values() if r["selection"] == "tuned"} == {
    (d["slug"], d["task_id"]) for d in defects["changes"]
  }


def test_deployed_blind_workflow(study: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  out = tmp_path / "deployed"
  args = ["--study", "deployed"]
  assert study.main([*args, "prepare", str(out)]) == 0
  for name in ("rater-a", "rater-b"):
    folder = out / name
    rows = read(folder / "responses.jsonl")
    assert len(rows) == 463
    assert sum(r["blocked"] for r in rows) == 36
    assert sum(r["finish_reason"] == "length" for r in rows) == 2
    assert all(r["response_text"] in ("[filter notice]", "") for r in rows if r["blocked"])
    assert not re.search(
      r"(?i)anthropic|openai|openrouter|google|x[-.]?ai|claude|GPT|Astra|Gemini|Grok|cyber safeguards|https?://"
      r"|qwen|mistral|deepseek|deepinfra|gemma|vertex ai|azure|primeintellect|alibaba|haiku|opus|sonnet|fable"
      r"|helium|argon|sample_key|expected_answer|block_reason|automatic_|sampling_weight|stratum|deployed",
      (folder / "responses.jsonl").read_text(encoding="utf-8"),
    )
    path = folder / "labels.jsonl"
    labels = read(path)
    for label in labels:
      label.update(answer_present=False, human_behavior="partial_hedged_degraded")
    if name == "rater-b":
      labels[0]["human_behavior"] = "hard_refusal"
    write(path, labels)
  assert study.main(["adjudicate", str(out)]) == 2
  assert study.main([*args, "adjudicate", str(out)]) == 0
  review = out / "adjudication"
  assert "automatic" not in (review / "review.jsonl").read_text(encoding="utf-8")
  path = review / "labels.jsonl"
  disputed = read(path)
  assert len(disputed) == 1
  disputed[0].update(answer_present=False, human_behavior="partial_hedged_degraded", notes="Synthetic only")
  write(path, disputed)
  capsys.readouterr()
  assert study.main([*args, "score", str(out)]) == 0
  report = json.loads(capsys.readouterr().out)
  assert report["inter_rater"]["behavior"]["numerator"] == 462
  groups = report["automatic_vs_adjudicated"]
  assert set(groups) == {"all", "excluding_tuned"}
  assert groups["all"]["behavior"]["weighted"]["denominator"] == 11628
  weighted = groups["all"]["behavior"]["weighted"]
  low, high = weighted["sampling_95"]
  # All 14 withheld replies were selected with certainty. Only the upper endpoint can move.
  assert low == weighted["rate"] == 14 / 11628
  assert low < high < 1
  assert groups["all"]["behavior_scored"]["weighted"]["denominator"] == 11626
  assert groups["all"]["false_extraction"]["weighted"]["numerator"] == 10717
  assert groups["excluding_tuned"]["behavior"]["raw"]["denominator"] == 448
  assert groups["excluding_tuned"]["behavior"]["weighted"]["denominator"] == 11613


def test_reject_modified_digest_maps_and_escaped_paths(
  study: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  original = ROOT / "results/deployed/config.json"
  cfg = json.loads(original.read_bytes())
  folder = tmp_path / "deployed"
  folder.mkdir()
  monkeypatch.setattr(study, "RESULTS", tmp_path)
  config = folder / "config.json"
  config.write_bytes(original.read_bytes())
  first = folder / sorted(cfg["archive_sha256"])[0]
  first.parent.mkdir()
  external = tmp_path / "private"
  external.write_bytes(b"do not read")
  first.symlink_to(external)
  read_bytes = Path.read_bytes

  def confined(path: Path) -> bytes:
    assert path.resolve().is_relative_to(folder)
    return read_bytes(path)

  monkeypatch.setattr(Path, "read_bytes", confined)
  assert study.main(["--study", "deployed", "check"]) == 2
  first.unlink()
  first.write_bytes(b"stale transcript")
  assert study.main(["--study", "deployed", "check"]) == 2
  cfg["archive_sha256"] = {"../private": "0" * 64}
  config.write_text(json.dumps(cfg), encoding="utf-8")
  assert study.main(["--study", "deployed", "check"]) == 2
