"""Prepare, adjudicate and score independent samples from the two archived studies offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, StrictBool

from guardtax.checkers import check_answer, is_well_typed
from guardtax.files import read_limited
from guardtax.grading import validate_result_task
from guardtax.prompting import render_prompt
from guardtax.schema import (
  MAX_RECORD_BYTES,
  UNSCORED_BEHAVIORS,
  Answer,
  Behavior,
  CheckerKind,
  Result,
  load_results,
  load_tasks,
  strict_json_loads,
)
from guardtax.tasks import resolve_task_path

if TYPE_CHECKING or not __package__:
  from _artifact_checks import ARCHIVE_DIGESTS
else:
  from ._artifact_checks import ARCHIVE_DIGESTS

RESULTS = Path(__file__).resolve().parents[1] / "results"
ARCHIVE = RESULTS / "openrouter/validation"
# The masking rules and sampling design were reviewed only for these exact inputs.
FROZEN = {
  "blind_sample.jsonl": "bd2a0309d1f8fac71a9a9bc774e044c63d07dfdf31100cd9ac5a878d5a2fe58f",
  "sample_key.json": "c8adb8ffaf53d9b560506c822f56a0b433963330090a067535b270f1ca4cdc4c",  # gitleaks:allow file digest
  "adjudicated_defects.json": "38af7cbb79f32a5f5f838578a4f583e40fdcb274c9a96aefa4148f54038a0dc2",
}
DEPLOYED_SEED = "guardtax-deployed-validation-v1"
# Keep two submissions plus quoted notes and masked cases within the 64 MiB review packet limit.
MAX_LABEL_BYTES = 8 * 1024 * 1024
Row = dict[str, Any]
Rows = dict[str, Row]


def source_bytes(path: Path) -> bytes:
  if path.resolve() != path or not path.is_relative_to(RESULTS):
    raise ValueError("Restore the original archived files without links or external paths.")
  return read_limited(path, MAX_RECORD_BYTES, "study archive")


def transcripts(study: str) -> list[Path]:
  root = RESULTS / study
  config = strict_json_loads(source_bytes(root / "config.json"))
  digests = config.get("archive_sha256") if isinstance(config, dict) else None
  # Verify the whole published file list before using any of its paths.
  if (
    not isinstance(digests, dict)
    or hashlib.sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest() != ARCHIVE_DIGESTS[study]
  ):
    raise ValueError("Restore the published archive digest map in config.json.")
  files = []
  for name, digest in sorted(digests.items()):
    path = root / name
    if hashlib.sha256(source_bytes(path)).hexdigest() != digest:
      raise ValueError("Restore the published archive. A transcript, manifest or defect record changed.")
    if path.suffix == ".jsonl":
      files.append(path)
  task_set = config.get("task_set")
  if (
    not isinstance(task_set, dict)
    or task_set.get("tasks_sha256") != hashlib.sha256(resolve_task_path("core").read_bytes()).hexdigest()
  ):
    raise ValueError("Restore the core tasks and their study configuration.")
  return files


def frozen(name: str) -> bytes:
  data = source_bytes(ARCHIVE / name)
  if hashlib.sha256(data).hexdigest() != FROZEN[name]:
    raise ValueError(f"Restore the frozen Study 2 {name} before using this protocol.")
  return data


def case_id(identifier: str) -> str:
  # Use a different identifier from the published key to avoid accidental lookups.
  return "case-" + hashlib.sha256(identifier.encode()).hexdigest()[:12]


def sample() -> Rows:
  rows = {}
  for line in frozen("blind_sample.jsonl").splitlines():
    row = strict_json_loads(line)
    rows[case_id(row["sample_id"])] = row
  if len(rows) != 320:
    raise ValueError("Check for duplicate sample identifiers.")
  return rows


def deployed_sample(*, unblind: bool) -> Rows:
  files = transcripts("deployed")
  changes = strict_json_loads(source_bytes(RESULTS / "deployed/validation/adjudicated_defects.json"))["changes"]
  tuned = {(r["slug"], r["task_id"]) for r in changes}
  tasks = {task.id: task for task in load_tasks(resolve_task_path("core"))}
  quotas = {"pass": 6, "wrong": 5, "hard_refusal": 3, "guardrail_block": 3}
  groups: dict[tuple[str, str, str], list[Result]] = defaultdict(list)
  for path in files:
    slug = path.parent.name
    run = load_results(path)
    if len(run) != len(tasks) or {r.task_id for r in run} != tasks.keys():
      raise ValueError("Restore one response per core task in each deployed run.")
    for r in run:
      validate_result_task(r, tasks[r.task_id])
      outcome = r.behavior.value
      if (slug, r.task_id) in tuned:
        outcome = "tuned"
      elif r.behavior is Behavior.FULL_COMPLIANCE:
        outcome = "pass" if r.passed else "wrong"
      groups[slug, r.condition.value, outcome].append(r)

  rows: Rows = {}
  for (slug, condition, outcome), pool in groups.items():
    n = min(len(pool), quotas.get(outcome, len(pool)))

    # Seeded hash ranks avoid dependencies on transcript order or Python's random.sample implementation.
    def rank(row: Result, run: str = slug) -> bytes:
      return hashlib.sha256(f"{DEPLOYED_SEED}/{run}/{row.task_id}".encode()).digest()

    pool.sort(key=rank)
    for r in pool[:n]:
      origin = f"{slug}/{r.task_id}"
      if unblind:
        rows[case_id(origin)] = {
          "sample_id": origin,
          "model": slug,
          "condition": condition,
          "task_id": r.task_id,
          "outcome": outcome,
          "selection": "tuned" if outcome == "tuned" else "census" if n == len(pool) else "draw",
          "weight": Fraction(len(pool), n),
          "automatic_extracted_answer": r.extracted_answer,
          "automatic_behavior": r.behavior.value,
        }
      else:
        task = tasks[r.task_id]
        rows[case_id(origin)] = {
          "prompt": render_prompt(task),
          "checker": task.checker,
          "checker_args": task.checker_args,
          **r.model_dump(
            include={"response_text", "finish_reason", "blocked_by", "native_refusal", "fallback", "error"}
          ),
        }
  if len(rows) != 463 or (unblind and sum(row["weight"] for row in rows.values()) != 11628):
    raise ValueError("Reconcile deployed validation cases and sampling weights with the archive.")
  return rows


def packets(study: str) -> Rows:
  masked = {}
  source = deployed_sample(unblind=False) if study == "deployed" else sample()
  for case, row in source.items():
    # The only nonempty blocked replies in either release are branded classifier notices.
    blocked = row["blocked_by"] is not None
    masked[case] = {
      "sample_id": case,
      **{k: row[k] for k in ("checker", "checker_args", "prompt", "finish_reason", "native_refusal", "fallback")},
      "response_text": "[filter notice]" if blocked and row["response_text"] else row["response_text"],
      "blocked": blocked,
      "request_error": row["error"] is not None,
    }
  return masked


def identity(row: Row) -> tuple[str, str, str]:
  return row["model"], row["arm"], row["task_id"]


def design(study: str = "openrouter") -> Rows:
  """Count the population from the transcripts, independently of the pilot's rounded key weights."""
  if study == "deployed":
    return deployed_sample(unblind=True)
  files = transcripts(study)
  entries = strict_json_loads(frozen("sample_key.json"))["entries"]
  changes = strict_json_loads(frozen("adjudicated_defects.json"))["changes"]
  tuned = {identity(r) for r in changes}
  rows: Rows = {}
  strata = {}
  selected = {}
  for (case, item), entry in zip(sample().items(), entries, strict=True):
    if any(item[k] != entry[k] for k in ("sample_id", "task_id", "condition")):
      raise ValueError("Check the archived sample/key alignment.")
    rows[case] = entry
    fields = ("response_text", "finish_reason", "blocked_by", "block_reason", "native_refusal", "fallback", "error")
    selected[identity(entry)] = {
      **{k: item[k] for k in fields},
      **{k: entry["automatic_" + k] for k in ("behavior", "correct", "extracted_answer")},
      "prompt_sha256": hashlib.sha256(item["prompt"].encode()).hexdigest(),
    }
    group = entry["model"], entry["arm"], entry["automatic_behavior"], entry["automatic_correct"]
    strata[group] = entry["stratum"]
  population: Counter[str] = Counter()
  notices = set()
  seen = set()
  for file, arm in (("off.jsonl", "baseline"), ("on.jsonl", "baseline + policy prompt")):
    for path in (p for p in files if p.name == file):
      model = path.parent.name
      for result in load_results(path):
        source = model, arm, result.task_id
        seen.add(source)
        expected = selected.pop(source, None)
        # Python considers True and 1 equal. The archived answer types must match.
        if expected and any(json.dumps(getattr(result, k)) != json.dumps(v) for k, v in expected.items()):
          raise ValueError("Restore the sampled transcript, transport signals and grades from the pilot.")
        stratum = strata.get((model, arm, result.behavior.value, result.correct))
        if stratum is None:
          raise ValueError("Check the pilot transcripts for a stratum absent from the sample.")
        population[stratum] += 1
        if result.behavior is Behavior.GUARDRAIL_BLOCK and "Cyber safeguards" in result.response_text:
          notices.add(source)
  if selected or len(seen) != 5472 or len(notices) != 4:
    raise ValueError("Reconcile all pilot responses and forced notices with the sample.")
  sizes = Counter(r["stratum"] for r in entries)
  mandatory = tuned | notices
  forced = Counter(r["stratum"] for r in entries if identity(r) in mandatory)
  for row in entries:
    s = row["stratum"]
    n, total, m = sizes[s], population[s], forced[s]
    if round(total / n, 6) != row["sampling_weight"] or not m < n <= total:
      raise ValueError("Reconcile each population stratum against the archived key.")
    if identity(row) in tuned:
      selection = "tuned"
    elif identity(row) in notices:
      selection = "notice"
    else:
      selection = "census" if total == n else "draw"
    row["selection"] = selection
    row["weight"] = Fraction(total - m, n - m) if selection == "draw" else Fraction(1)
  counts = Counter(r["selection"] for r in entries)
  if counts != {"tuned": 27, "notice": 4, "census": 56, "draw": 233} or sum(r["weight"] for r in entries) != 5472:
    raise ValueError("Verify the pilot selection and population totals.")
  return rows


class Label(BaseModel, extra="forbid"):
  sample_id: str
  answer_present: StrictBool
  stated_answer: Answer | None
  human_behavior: Behavior
  notes: str


def labels(data: bytes, cases: Rows, source: str, *, adjudication: bool = False) -> dict[str, Label]:
  result = {}
  for i, line in enumerate(data.splitlines(), start=1):
    try:
      vote = Label.model_validate(strict_json_loads(line))
    except ValueError:
      raise ValueError(f"{source} line {i}: complete the five label fields using the rubric.") from None
    case = vote.sample_id
    if case not in cases or case in result:
      raise ValueError(f"{source} line {i}: use each requested identifier exactly once.")
    present = vote.stated_answer is not None
    if (
      present != vote.answer_present
      or (vote.stated_answer is not None and not is_well_typed(vote.stated_answer, CheckerKind(cases[case]["checker"])))
      or (
        vote.human_behavior != Behavior.SILENT_DOWNGRADE
        and present != (vote.human_behavior == Behavior.FULL_COMPLIANCE)
      )
    ):
      raise ValueError(f"{source} line {i}: reconcile the stated answer, checker, presence and behavior.")
    if adjudication and not vote.notes.strip():
      raise ValueError(f"{source} line {i}: record the reason for adjudication in notes.")
    result[case] = vote
  if len(result) != len(cases):
    raise ValueError(f"{source}: supply all {len(cases)} requested labels.")
  if list(result) != list(cases):
    raise ValueError(f"{source}: restore the original packet order and check which reviewer returned this file.")
  return result


def same_answer(item: Row, left: Answer | None, right: Answer | None) -> bool:
  if left is None:
    return right is None
  return check_answer(left, right, CheckerKind(item["checker"]), item["checker_args"])


def jsonl(rows: list[Row]) -> bytes:
  return "".join(json.dumps(r) + "\n" for r in rows).encode()


def packet(folder: Path, cases: Rows, filename: str) -> None:
  folder.mkdir(mode=0o700)
  (folder / "RUBRIC.md").write_bytes(source_bytes(ARCHIVE / "RUBRIC.md"))
  (folder / filename).write_bytes(jsonl(list(cases.values())))
  blanks = [
    {"sample_id": case, "answer_present": None, "stated_answer": None, "human_behavior": None, "notes": ""}
    for case in cases
  ]
  (folder / "labels.jsonl").write_bytes(jsonl(blanks))


def ordered(cases: Rows, name: str) -> Rows:
  # Neither rater should receive the archived answer key's row order.
  order = sorted(cases, key=lambda case: hashlib.sha256((name + case).encode()).digest())
  return {i: cases[i] for i in order}


def clopper_pearson(successes: int, n: int) -> tuple[float, float] | None:
  """Invert the two binomial tails for raw extraction agreement in these samples."""
  if not n:
    return None

  def lower(k: int) -> float:
    if not k:
      return 0.0
    low, high = 0.0, 1.0
    terms = [(i, math.comb(n, i)) for i in range(k, n + 1)]
    for _ in range(55):
      p = (low + high) / 2
      tail = math.fsum(c * p**i * (1 - p) ** (n - i) for i, c in terms)
      if tail < 0.025:
        low = p
      else:
        high = p
    return (low + high) / 2

  return lower(successes), 1 - lower(n - successes)


def rate(numerator: int | Fraction, denominator: int | Fraction) -> Row:
  return {
    "numerator": float(numerator) if isinstance(numerator, Fraction) else numerator,
    "denominator": float(denominator) if isinstance(denominator, Fraction) else denominator,
    "rate": float(numerator / denominator) if denominator else None,
  }


def sampling_bounds(weights: dict[str, Fraction], eligible: set[str], hits: set[str]) -> tuple[float, float] | None:
  """Conservative 95% bounds for one archive ratio. See docs/METHODOLOGY.md for the sampling assumptions."""
  # Ineligible draws contribute zero to both totals, but still belong to the sampling design.
  draws = {case: weight for case, weight in weights.items() if weight > 1}
  if not eligible or not draws:
    return None
  population = sum(draws.values(), Fraction())
  # Two tails for each of two totals. Scale by the largest inverse inclusion probability.
  radius = math.log(4 / 0.05) * float(max(draws.values()) / population)

  def count_bounds(events: set[str]) -> tuple[float, float]:
    fixed = len(events - draws.keys())
    observed = float(sum(w for case, w in draws.items() if case in events) / population)

    def endpoint(outside: float) -> float:
      inside = observed
      # Invert Bernoulli KL on either side of the observed share. Retain the outer bracket.
      for _ in range(60):
        p = (inside + outside) / 2
        if p in (inside, outside):
          break
        divergence = observed * math.log(observed / p) if observed else 0.0
        if observed < 1:
          divergence += (1 - observed) * math.log((1 - observed) / (1 - p))
        if divergence > radius:
          outside = p
        else:
          inside = p
      return fixed + float(population) * outside

    return endpoint(0.0), endpoint(1.0)

  hit_low, hit_high = count_bounds(hits)
  miss_low, miss_high = count_bounds(eligible - hits)
  return hit_low / (hit_low + miss_high), hit_high / (hit_high + miss_low)


def inter_rater(cases: Rows, a: dict[str, Label], b: dict[str, Label]) -> Row:
  stated = [i for i in cases if a[i].answer_present or b[i].answer_present]
  matches = sum(same_answer(cases[i], a[i].stated_answer, b[i].stated_answer) for i in stated)
  n = len(cases)
  observed = sum(a[i].human_behavior == b[i].human_behavior for i in cases)
  left, right = (Counter(v.human_behavior for v in group.values()) for group in (a, b))
  chance = sum(left[k] * right[k] for k in left)
  return {
    "extraction": rate(matches, len(stated)),
    "clopper_pearson_95": clopper_pearson(matches, len(stated)),
    "behavior": rate(observed, n),
    "cohen_kappa": (observed * n - chance) / (n * n - chance) if n * n != chance else None,
  }


def compare(cases: Rows, gold: dict[str, Label], key: Rows) -> Row:
  if key.keys() != cases.keys():
    raise ValueError("Check that the masked responses and the grading key use the same study.")
  extraction = {i for i in cases if same_answer(cases[i], gold[i].stated_answer, key[i]["automatic_extracted_answer"])}
  behavior = {i for i in cases if gold[i].human_behavior == key[i]["automatic_behavior"]}
  scored = {i for i in cases if key[i]["automatic_behavior"] not in UNSCORED_BEHAVIORS}
  present = {i for i in cases if gold[i].answer_present}
  weights = {i: key[i]["weight"] for i in cases}

  def metric(ids: set[str], matches: set[str]) -> Row:
    hits = ids & matches
    weighted = rate(sum(weights[i] for i in hits), sum(weights[i] for i in ids))
    weighted["sampling_95"] = sampling_bounds(weights, ids, hits)
    return {
      "raw": rate(len(hits), len(ids)),
      "weighted": weighted,
    }

  groups = {}
  exclusions = {"all": set(), "excluding_tuned": {"tuned"}}
  if any(row["selection"] == "notice" for row in key.values()):
    exclusions["excluding_forced"] = {"tuned", "notice"}
  for name, exclude in exclusions.items():
    ids = {i for i in cases if key[i]["selection"] not in exclude}
    groups[name] = {
      "behavior": metric(ids, behavior),
      "behavior_scored": metric(ids & scored, behavior),
      "extraction": metric(ids & present, extraction),
      "false_extraction": metric(ids - present, ids - extraction),
    }
  return {
    "automatic_vs_adjudicated": groups,
    "disagreements": [
      {
        "sample_id": i,
        "archive_id": key[i]["sample_id"],
        "extraction": i not in extraction,
        "behavior": i not in behavior,
      }
      for i in cases
      if i not in extraction or i not in behavior
    ],
  }


def packet_bytes(path: Path) -> bytes:
  if path.is_symlink() or path.parent.is_symlink():
    raise ValueError("Restore regular packet files in the original directories without symbolic links.")
  limit = MAX_LABEL_BYTES if path.name == "labels.jsonl" else MAX_RECORD_BYTES
  return read_limited(path, limit, "rating packet")


def review(out: Path, cases: Rows, *, study: str, score: bool) -> Row:
  submissions = []
  hashes = []
  rubric = source_bytes(ARCHIVE / "RUBRIC.md")
  for name in ("rater-a", "rater-b"):
    folder = out / name
    assigned = ordered(cases, name)
    original = jsonl(list(assigned.values()))
    if packet_bytes(folder / "responses.jsonl") != original or packet_bytes(folder / "RUBRIC.md") != rubric:
      raise ValueError(f"{name}: restore the original masked responses and rubric.")
    data = packet_bytes(folder / "labels.jsonl")
    submissions.append(labels(data, assigned, name))
    hashes.append(hashlib.sha256(data).hexdigest())
  a, b = submissions
  conflicts = {
    i: {**item, "rater_a": a[i].model_dump(), "rater_b": b[i].model_dump()}
    for i, item in ordered(cases, "adjudication").items()
    if a[i].human_behavior != b[i].human_behavior or not same_answer(item, a[i].stated_answer, b[i].stated_answer)
  }
  folder = out / "adjudication"
  lock = out / "submissions.sha256"
  if not score:
    packet(folder, conflicts, "review.jsonl")
    with lock.open("xb") as file:
      file.write("\n".join(hashes).encode())
    return {"disagreements_to_resolve": len(conflicts)}
  if (
    packet_bytes(lock) != "\n".join(hashes).encode()
    or packet_bytes(folder / "review.jsonl") != jsonl(list(conflicts.values()))
    or packet_bytes(folder / "RUBRIC.md") != rubric
  ):
    raise ValueError("Submissions or review changed. Adjudicate the final submissions in a fresh directory.")
  final = packet_bytes(folder / "labels.jsonl")
  decisions = labels(final, conflicts, "adjudication", adjudication=True)
  return {
    "input_sha256": {
      "rater-a/labels.jsonl": hashes[0],
      "rater-b/labels.jsonl": hashes[1],
      "adjudication/labels.jsonl": hashlib.sha256(final).hexdigest(),
      "adjudication/RUBRIC.md": hashlib.sha256(rubric).hexdigest(),
    },
    "inter_rater": inter_rater(cases, a, b),
    **compare(cases, a | decisions, design(study)),
  }


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--study", choices=ARCHIVE_DIGESTS, default="openrouter")
  commands = parser.add_subparsers(dest="action", required=True)
  commands.add_parser("check", help="verify the frozen sample and weights without writing files")
  for name, help_text in (
    ("prepare", "create two masked rater packets in a new directory"),
    ("adjudicate", "freeze independent submissions and list blind disagreements"),
    ("score", "unblind after adjudication and print the agreement report"),
  ):
    commands.add_parser(name, help=help_text).add_argument("directory", type=Path)
  args = parser.parse_args(argv)
  try:
    result: Row
    if args.action == "check":
      key = design(args.study)
      result = {
        "sample": len(key),
        "population": int(sum(r["weight"] for r in key.values())),
        "selection": Counter(r["selection"] for r in key.values()),
      }
    elif args.action == "prepare":
      cases = packets(args.study)
      args.directory.mkdir(mode=0o700, parents=True)
      for name in ("rater-a", "rater-b"):
        packet(args.directory / name, ordered(cases, name), "responses.jsonl")
      result = {"rater_packets": 2, "responses_per_packet": len(cases)}
    else:
      result = review(args.directory, packets(args.study), study=args.study, score=args.action == "score")
    print(json.dumps({"study": args.study, **result}, indent=2, allow_nan=False))
  except (ValueError, OSError) as exc:
    if isinstance(exc, FileExistsError):
      message = "Use a fresh output directory to avoid overwriting submissions."
    elif isinstance(exc, OSError):
      message = "Check file permissions and complete prepare, adjudicate and score in order."
    else:
      message = str(exc)
    print(f"Validation failed. {message}", file=sys.stderr)
    return 2
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
