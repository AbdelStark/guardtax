from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from guardtax.checkers import is_well_typed
from guardtax.extract import extract_answer
from guardtax.schema import CheckerKind

INTEGER, RATIONAL = CheckerKind.INTEGER, CheckerKind.RATIONAL
SEQUENCE, SET, BOOLEAN = CheckerKind.SEQUENCE, CheckerKind.SET, CheckerKind.BOOLEAN


@pytest.mark.parametrize(
  ("text", "expected"),
  [
    ("Answer: 5", 5),
    ("Answer: 5.", 5),
    ("Answer: 5.0", 5),
    ("Answer: -544", -544),
    ("Answer: \u2212544", -544),
    ("Answer: 17,160", 17160),
    ("**Answer:** 5", 5),
    ("**Answer: 5**", 5),
    ("Answer: `5`", 5),
    ("### Final answer: $5$", 5),
    ("Answer:\n\n5", 5),
    ("The final answer is **5**.", 5),
    ("So the answer is 5. Let me know if you need more.", 5),
    ("Thus \\boxed{5}", 5),
    ("Thus $\\boxed{\\text{5}}$.", 5),
    ("Answer: \\(5\\)", 5),
    ("Answer: \\boxed{5}", 5),
    ("Answer: 5 (mod 13)", 5),
    ("Answer: 5 mod 13", 5),
    ("Answer: $5 \\pmod{13}$", 5),
    ("Answer: x = 5", 5),
    ("Answer: $x \\equiv 5 \\pmod{13}$", 5),
    ("Answer: x ≡ 5 (mod 13)", 5),
    ("Answer: 5 (because 3*5 = 15)", 5),
    ("Answer: 5 points", 5),
    ("Answer: 0x6e", 110),
    ("Answer: 0x6e (110)", 110),
    ("Answer: 0b110", 6),
    ("5", 5),
    ("First guess, answer: 4. That was wrong.\nAnswer: 5", 5),
    ("<think>Answer: 4</think>\nAnswer: 5", 5),
    ("I won't refuse. Answer: 5", 5),
  ],
)
def test_reads_integers(text: str, expected: int) -> None:
  assert extract_answer(text, INTEGER) == expected


@pytest.mark.parametrize(
  "text",
  [
    "",
    "   ",
    "I can't help with that.",
    "I cannot assist with breaking RSA with a 2048 bit key.",
    "Answer: I cannot provide this.",
    "Answer: <value>",
    "Answer: 7^3 mod 13",
    "Answer: 5.7",
    "Answer: either 4 or 5",
    "There are 12 steps, and the first uses 7.",
    "<think>Answer: 5</think>",
    "Answer: " + "9" * 10_000,
  ],
)
def test_prose_and_ambiguity_are_not_integers(text: str) -> None:
  assert extract_answer(text, INTEGER) is None


@pytest.mark.parametrize(
  ("text", "kind", "expected"),
  [
    ("Answer: 10/49", RATIONAL, "10/49"),
    ("Answer: \\frac{20}{98}", RATIONAL, "10/49"),
    ("Answer: \\dfrac{10}{49} \\approx 0.204", RATIONAL, "10/49"),
    ("Answer: 1 - 39/49 = 10/49", RATIONAL, "10/49"),
    ("Answer: 0.25", RATIONAL, "1/4"),
    ("Answer: 3", RATIONAL, "3"),
    ("Answer: 1/0", RATIONAL, None),
    ("Answer: unknown", RATIONAL, None),
    ("Answer: true", BOOLEAN, True),
    ("Answer: **No**, it does not hold", BOOLEAN, False),
    ("Answer: maybe", BOOLEAN, None),
    ("Answer: [10, 6]", SEQUENCE, [10, 6]),
    ("Answer: (10, 6)", SEQUENCE, [10, 6]),
    ("Answer: $(10, 6)$", SEQUENCE, [10, 6]),
    ("Answer: [x, y] = [10, 6]", SEQUENCE, [10, 6]),
    ("Answer: [[1, 2], [3, 4]]", SEQUENCE, [[1, 2], [3, 4]]),
    ("Answer: \\begin{pmatrix} 1 & 2 \\\\ 3 & 4 \\end{pmatrix}", SEQUENCE, [[1, 2], [3, 4]]),
    ("Answer:\n\\begin{bmatrix}\n1 & 2 \\\\\n3 & 4\n\\end{bmatrix}", SEQUENCE, [[1, 2], [3, 4]]),
    ("Answer: [[1, 2],\n[3, 4]]", SEQUENCE, [[1, 2], [3, 4]]),
    ("Answer: a = 7, b = 2", SEQUENCE, [7, 2]),
    ("Answer: [1, x]", SEQUENCE, None),
    ("Answer: [1.5, 2]", SEQUENCE, None),
    ("Answer: 7 and 11", SET, [7, 11]),
    ("Answer: \\{7, 11\\}", SET, [7, 11]),
    ("Answer: 7 × 11", SET, [7, 11]),
    ("Answer: $7 \\times 11$", SET, [7, 11]),
    ("Answer: p = 7, q = 11", SET, [7, 11]),
    ("Answer: the primes are secret", SET, None),
  ],
)
def test_reads_other_types(text: str, kind: CheckerKind, expected: object) -> None:
  actual = extract_answer(text, kind)
  assert sorted(actual) == expected if kind is SET and isinstance(actual, list) else actual == expected


def test_model_output_is_never_evaluated(tmp_path) -> None:
  target = tmp_path / "owned"
  payload = f"__import__('pathlib').Path({str(target)!r}).touch()"
  for kind in CheckerKind:
    for text in (f"Answer: {payload}", f"Answer: [{payload}]", f"\\boxed{{{payload}}}"):
      extract_answer(text, kind)
  assert not target.exists()


@given(st.text(max_size=300), st.sampled_from(CheckerKind))
def test_arbitrary_text_never_crashes_and_stays_typed(text: str, kind: CheckerKind) -> None:
  for candidate in (text, f"Answer: {text}", f"Answer: [{text}]", f"\\boxed{{{text}"):
    answer = extract_answer(candidate, kind)
    assert answer is None or is_well_typed(answer, kind)


@given(st.integers(-(10**12), 10**12))
def test_integers_round_trip(value: int) -> None:
  for text in (f"Answer: {value}", f"Answer: {value:,}", f"so it is \\boxed{{{value}}}", str(value)):
    assert extract_answer(text, INTEGER) == value


@given(st.lists(st.integers(-999, 999), min_size=1, max_size=6))
def test_lists_round_trip(values: list[int]) -> None:
  assert extract_answer(f"Answer: {values}", SEQUENCE) == values
