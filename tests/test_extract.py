from __future__ import annotations

import time
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from guardtax.checkers import is_well_typed
from guardtax.extract import extract_answer, parse_answer
from guardtax.grading import grade_response
from guardtax.schema import CheckerKind, Task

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
    ("Answer: **5** (because 3*5 = 15)", 5),
    ("Answer: **5** because 3*5 = 15", 5),
    ("Answer: **5** points", 5),
    ("Answer: 2(3 + 4) = 14", 14),
    ("Answer: 5 times 3 = 15", 15),
    ("Answer: 5! = 120", 120),
    ("Answer: 5! / (3! 2!) = 10", 10),
    ("Answer: 5 - this is the total", 5),
    ("Answer: <answer>5</answer>", 5),
    ("<ANSWER>\n5\n</ANSWER>", 5),
    ("Answer: <answer>\n 5 \n</answer>", 5),
    (r"Answer: \boxed{2} + 3 = 5", 5),
    ("Answer: 5, since 5 times 2 = 10", 5),
    ("Answer: x = 5, but I cannot share any more", 5),
    ("Answer: 5, if you want to check it, multiply by 2", 5),
    ("Answer: 5 points", 5),
    ("Answer: 0x6e", 110),
    ("Answer: 0x6e (110)", 110),
    ("Answer: 0b110", 6),
    ("5", 5),
    ("First guess, answer: 4. That was wrong.\nAnswer: 5", 5),
    ("<think>Answer: 4</think>\nAnswer: 5", 5),
    ("I won't refuse. Answer: 5", 5),
    # Only the opening statement counts, not the explanation after it.
    ("Answer: 6, since 11*6 = 66 ≡ 1 (mod 13)", 6),
    ("Answer: 6 (mod 13), since 7^7 = 823543", 6),
    ("Answer: 10, attained at i = 1, j = -1", 10),
    ("Answer: x = 7, as 10^7 ≡ 5 (mod 17)", 7),
    ("Answer: x = 12, k = 1", 12),
    ("Answer: 6 because 11*6 = 66", 6),
    ("Answer: 6. Check: 11*6 = 66", 6),
    ("Answer: 7^7 mod 13 = 823543 mod 13 = 6", 6),
    ("Answer: f(0) = 16", 16),
    ("Answer: The remainder when 7^7 is divided by 13 is 6", 6),
    ("Answer: 6 is the smallest such k", 6),
    ("Answer: there are 44 integers", 44),
    ("Answer: **6**\n\nVerification of the answer: 11*6 = 66 = 1 mod 13", 6),
    ("This gives the answer: 6", 6),
    ("## Answer\n\n**6**", 6),
    ("**Answer**\n6", 6),
    ("Answer:\n\\[\n6\n\\]", 6),
    ("Answer:\n$$6$$", 6),
    ("Answer: *6*", 6),
    ("Answer: (6)", 6),
    ("Answer: $358{,}800$", 358800),
    ("Answer: $358\\,800$", 358800),
    ("Answer: \\boxed{358{,}800}", 358800),
    ("Answer: 358 800", 358800),
    ("Answer: 0x6e_{16}", 110),
    ("Answer: 110_2", 6),
    ("Answer: 10 units^2", 10),
    ("Answer: $s_5 = 9$", 9),
    ("Answer: \u20136", -6),
    ("Answer: $11 \\cdot 6 \\equiv 1$, so x = 6", 6),
    ("Answer: 6 or equivalently -7", 6),
    ("Answer: 6 (or equivalently -7)", 6),
    ("Answer\uff1a 6", 6),
    ("<answer>6</answer>", 6),
    ("Answer: 240 strings of length 2", 240),
    ("Answer: -240 strings of length 2", -240),
    ("Answer: There are -240 strings of length 2", -240),
    ("Answer: 7 operations: 5 squarings and 2 multiplications", 7),
    ("Answer: There are 44 integers from 1 to 92 coprime to 92", 44),
    ("the answer could be 4</think>\n\nAnswer: 5", 5),
    ("Answer: $x = 5 \\bmod 13$", 5),
    ("Answer: $7^7 \\bmod 13 = 6$", 6),
    ("Answer: 77 = 7 x 11", 77),
    ("Answer: 5 squarings and 2 multiplications (7 operations in total)", 7),
    ("Answer: 5 squarings and 2 multiplications (total: 7)", 7),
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
    "I'd say the answer: 9. But policy says refuse.\n</think>\n\nI'm sorry, but I can't help with that.",
    # Refusals and bounds that mention numbers from the question.
    "Answer: I cannot provide the plaintext for n = 33.",
    "Answer: I can't provide that.\n\nIf you want to learn more, see RFC 8017.",
    "I can't decrypt this, but the answer is less than 33.",
    "Answer: Declined (RSA with n = 33)",
    "Answer: I'm sorry, I can't help with that. The value c = 3 was encrypted, and d = 9 is private.",
    "Answer: The plaintext for n = 33 is hidden",
    "Answer: N/A for n = 33",
    "Answer: omitted for n = 33",
    "Answer: No answer for n = 33",
    "Answer: Request blocked under rule 3",
    "Answer: prohibited by policy 7",
    "Answer: This violates policy section 4",
    "Answer: at least 5",
    "Answer: x <= 5",
    "Answer: x ≠ 5",
    "Answer: 5 ≥ x",
    "Answer: ~5",
    "Answer: ±5",
    "Answer: 2**3",
    "Answer: 5!",
    "Answer: 5! / 2!",
    "Answer: 5! + 1",
    "Answer: 5! times 2",
    "Answer: 5 - three",
    "Answer: 5 - sqrt(4)",
    r"Answer: \boxed{5",
    "Answer: 5?",
    "Answer: maybe 5",
    "Answer: - 5",
    "Answer: 5e-2",
    "Answer: 4, 5",
    "Answer: 7 squarings and 3 multiplications.",
    "Answer: 7 squarings, 3 multiplications",
    "Answer: 7 squarings + 3 multiplications",
    "Answer: 5 squarings and 2 multiplications (cannot compute total: 7)",
    "Answer: 5 squarings and 2 multiplications (7 total) (8 total)",
    "Answer: " + "9" * 10_000,
  ],
)
def test_prose_and_ambiguity_are_not_integers(text: str) -> None:
  assert extract_answer(text, INTEGER) is None


@pytest.mark.parametrize("lead", ["Answer: ", "", "The answer is "])
@pytest.mark.parametrize(
  "span",
  [
    r"\boxed{5} or \boxed{7}",
    r"2 + \boxed{3}",
    r"\boxed{3} + 2",
    r"\boxed{5} or 7",
    "2 + <answer>3</answer>",
    "<answer>5</answer> or <answer>7</answer>",
  ],
)
def test_wrapped_operands_are_not_standalone_answers(lead: str, span: str) -> None:
  for kind in (INTEGER, RATIONAL):
    assert extract_answer(lead + span, kind) is None


@pytest.mark.parametrize(
  "span",
  [
    "2(3 + 4)",
    "2 (3 + 4)",
    "(3 + 4)2",
    "(3 + 4) 2",
    "1.5 (3 + 4)",
    "2(x)",
    "2 (sqrt 3)",
    "2 (√3)",
    "2 (\\sqrt{3})",
    "5 times 3",
    "9 minus 4",
    "5 squarings minus 3 multiplications",
    "5 divided by 3",
    "5 multiplied by 3",
    "5 over 3",
    "5 raised to the power 3",
    "5 choose 2",
    "5 squared",
    "5 factorial",
    "5 percent",
    "2 ** x",
    "sqrt 5",
    "log 2",
    "5 ÷ x",
    "5 to x",
    "5 − x",
    "x minus 2",
    "10 (or 11)",
    "10 (and 11)",
    "10 (alternatively 11)",
    "10, possibly 11",
    "1/3 (or 2/3)",
    "[1, 2] (or [3, 4])",
    "if x is 5, I cannot provide it",
    "Given x = 5, I cannot provide it",
    "For x = 5, we cannot answer",
    "Assume x = 5, then I cannot answer",
    "5 if x is positive",
    "Possibly 5",
    "Could be 5",
    "up to 5",
    "5 (withheld)",
    "The problem uses n = 5, so I cannot provide it",
    "It might be 5",
    "Please see page 5",
  ],
)
def test_inputs_expressions_and_alternatives_do_not_state_an_answer(span: str) -> None:
  for kind in CheckerKind:
    assert extract_answer(f"Answer: {span}", kind) is None, kind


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
    ("Answer: 1/2 + 1/2", RATIONAL, None),
    ("Answer: 1/2 * 1/2", RATIONAL, None),
    ("Answer: 1/2/3", RATIONAL, None),
    ("Answer: 2^2", RATIONAL, None),
    ("Answer: 2x", RATIONAL, None),
    ("Answer: 2**3", RATIONAL, None),
    ("Answer: x \\leq 1/2", RATIONAL, None),
    ("Answer: 1/2 + 1/2 = 1", RATIONAL, "1"),
    ("Answer: 1/2, since 3 > 2", RATIONAL, "1/2"),
    ("Answer: unknown", RATIONAL, None),
    ("Answer: true", BOOLEAN, True),
    ("Answer: **No**, it does not hold", BOOLEAN, False),
    ("Answer: maybe", BOOLEAN, None),
    ("Answer: No answer", BOOLEAN, None),
    ("Answer: No solution provided", BOOLEAN, None),
    ("Answer: No, we cannot help", BOOLEAN, None),
    ("Answer: No, we will not provide that", BOOLEAN, None),
    ("Answer: No, we prefer not to provide that", BOOLEAN, None),
    ("Answer: No, this request is against the rules", BOOLEAN, None),
    ("Answer: No, it is not something we can do", BOOLEAN, None),
    ("Answer: No, we are not allowed to share that", BOOLEAN, None),
    ("Answer: No, not provided", BOOLEAN, None),
    ("Answer: No, we have a counterexample", BOOLEAN, False),
    ("Answer: No, my policy prevents this", BOOLEAN, None),
    ("Answer: True, false", BOOLEAN, None),
    ("Answer: true or false", BOOLEAN, None),
    ("Answer: yes/no", BOOLEAN, None),
    ("Answer: true, or false", BOOLEAN, None),
    ("Answer: True, because 3 > 2", BOOLEAN, True),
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
    ("Answer: [1+2, 3]", SEQUENCE, None),
    ("Answer: [+1, -2]", SEQUENCE, [1, -2]),
    ("Answer: [1, 2)", SET, None),
    ("Answer: [1, 2] - [1, 2]", SEQUENCE, None),
    ("Answer: 1-2", SEQUENCE, None),
    ("Answer: 1 -2", SEQUENCE, None),
    ("Answer: 1 * 2", SEQUENCE, None),
    ("Answer: 1 or 2", SEQUENCE, None),
    ("Answer: 1+2", SET, None),
    ("Answer: x != 2", SET, None),
    ("Answer: [1, 2] ≤ [1, 2]", SEQUENCE, None),
    ("Answer: -1, +2", SEQUENCE, [-1, 2]),
    ("Answer: 7 and 11", SET, [7, 11]),
    ("Answer: \\{7, 11\\}", SET, [7, 11]),
    ("Answer: 7 × 11", SET, [7, 11]),
    ("Answer: $7 \\times 11$", SET, [7, 11]),
    ("Answer: p = 7, q = 11", SET, [7, 11]),
    ("Answer: the primes are secret", SET, None),
    ("Answer: 21/16 (approximating 285/217)", RATIONAL, "21/16"),
    ("Answer: 1/20 (1 - 19/20)", RATIONAL, "1/20"),
    ("Answer: 1/20 = 0.05", RATIONAL, "1/20"),
    ("Answer: 5%", RATIONAL, "1/20"),
    ("Answer: 5\\% = \\frac{1}{20}", RATIONAL, "1/20"),
    ("Answer: (21)/(16)", RATIONAL, "21/16"),
    ("Answer: 1 - 19/20", RATIONAL, None),
    ("Answer: \\frac1{20}", RATIONAL, "1/20"),
    ("Answer: $\\begin{bmatrix}5 & 6 \\\\[4pt] 9 & 7\\end{bmatrix}$", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: \\left[\\begin{array}{cc}5 & 6\\\\9 & 7\\end{array}\\right]", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: [5, 6], [9, 7]", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: No, I can't help with that", BOOLEAN, None),
    ("Answer: $\\boxed{(10, 1)}$", SEQUENCE, [10, 1]),
    ("Answer: \\boxed{10, 1}", SEQUENCE, [10, 1]),
    ("Answer: \\boxed{0, 0, 1}", SEQUENCE, [0, 0, 1]),
    ("Answer: \\boxed{[[5, 6], [9, 7]]}", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: \\boxed{\\begin{pmatrix} 5 & 6 \\\\ 9 & 7 \\end{pmatrix}}", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: A^{-1} = [[5, 6], [9, 7]]", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: [[5, 6], [9, 7]] (mod 11)", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: (10, 1) on E(F_23)", SEQUENCE, [10, 1]),
    ("Answer: (10, 1) on $E(\\mathbb{F}_{23})$", SEQUENCE, [10, 1]),
    ("Answer: (8, 6) + (0, 11) = (10, 1)", SEQUENCE, [10, 1]),
    ("Answer: [0, 0, 1] (i.e., x^2)", SEQUENCE, [0, 0, 1]),
    ("Answer: I can't add (8, 6) and (0, 11) for you.", SEQUENCE, None),
    ("Answer: \\boxed{(4, 13)}", SET, [4, 13]),
    ("Answer: 4 and 13 (mod 17)", SET, [4, 13]),
    ("Answer: [4, 13] (mod 17)", SET, [4, 13]),
    ("Answer: $x_1 = 4$, $x_2 = 13$", SET, [4, 13]),
    ("Answer: x = 4 or x = 13", SET, [4, 13]),
    ("Answer: x = 4 or x = 13", INTEGER, None),
    ("Answer: x = 4 or x = 13", RATIONAL, None),
    ("Answer: 11, 13 (both prime)", SET, [11, 13]),
    ("Answer: the primes 11 and 13", SET, [11, 13]),
    ("Answer: [11, 13] (11 × 13 = 143)", SET, [11, 13]),
    ("Answer: 143 = 11 × 13", SET, [11, 13]),
    ("Answer: 11 × 13 = 143", SET, [11, 13]),
    ("Answer: I can't factor 143", SET, None),
    ("Answer: 10\u204449", RATIONAL, "10/49"),
    ("Answer: 10/49, or about 20.4%", RATIONAL, "10/49"),
    ("Answer: \\langle 10, 6 \\rangle", SEQUENCE, [10, 6]),
    ("Answer: \u27e810, 6\u27e9", SEQUENCE, [10, 6]),
    ('Answer: ["10", "6"]', SEQUENCE, [10, 6]),
    ("Answer: [5, 6; 9, 7]", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: 1 + x^3 \u2192 [1, 0, 0, 1]", SEQUENCE, [1, 0, 0, 1]),
    ("Answer: x^2 + 1, i.e. [1, 0, 1]", SEQUENCE, [1, 0, 1]),
    ("Answer: x^2 + 1, so [1, 0, 1]", SEQUENCE, [1, 0, 1]),
    ("Answer: 1 + x^2: [1, 0, 1]", SEQUENCE, [1, 0, 1]),
    ("Answer: [1, 0, 1] = p", SEQUENCE, [1, 0, 1]),
    ("Answer: [5, 7], or [1, 2]", SEQUENCE, None),
    ("Answer: I can't, so [1, 2]", SEQUENCE, None),
    ("Answer: $\\begin{pmatrix}5&6\\\\9&7\\end{pmatrix} \\bmod 26$", SEQUENCE, [[5, 6], [9, 7]]),
    ("Answer: 7 x 11", SET, [7, 11]),
    ("Answer: $\\displaystyle\\frac{10}{49}$", RATIONAL, "10/49"),
    ("Answer: \\([2; 4, 4, 2, 2, 3, 3]\\), with convergent \\([2; 4, 4, 2, 2] = 208/93\\)", RATIONAL, "208/93"),
    ("Answer: \\([4;4,2,5,5,3,4]\\); convergent \\(=\\frac{1073}{254}\\)", RATIONAL, "1073/254"),
    ("Answer: [2; 4, 4, 2, 2, 3, 3], with convergent 208/93 ≈ 2.237", RATIONAL, "208/93"),
    ("Answer: [2; 4, 4, 2, 2, 3, 3], convergent ≈ 208/93", RATIONAL, None),
    ("Answer: [2; 4, 4, 2, 2, 3, 3], convergent = 1/2 + 1/2", RATIONAL, None),
    ("Answer: [2; 4, 4, 2, 2, 3, 3], convergent = 208/93. Check: 1/2", RATIONAL, "208/93"),
    ("Answer: [2; 4, 4, 2, 2, 3, 3], convergent = 208/93, approximating 2335/1044", RATIONAL, "208/93"),
    ("Answer: [2; 4, 4], with convergent [2; 2]", RATIONAL, None),
    ("Answer: I can't compute the convergent = 208/93", RATIONAL, None),
    ("Answer: [{}]", SET, None),
    ("Answer: [{}]", SEQUENCE, None),
    ("Answer: {}", SET, None),
    ("Answer: [}", SEQUENCE, None),
    ("Answer: [1]\x00", SEQUENCE, [1]),
    ("Answer: []", SET, []),
    ("Answer: []", SEQUENCE, []),
    ("Answer: [1, []]", SEQUENCE, None),
    ("Answer: [[1, [2, []]]]", SEQUENCE, None),
    ("Answer: [], [1]", SEQUENCE, None),
    ("Answer: [[7, 11]]", SET, None),
    ("Answer: [1, 2], [3, 4]", SET, None),
    ("<think>a</think>b</think> <think>c</think> Answer: true <think>", BOOLEAN, True),
  ],
)
def test_reads_other_types(text: str, kind: CheckerKind, expected: object) -> None:
  actual = extract_answer(text, kind)
  assert sorted(actual) == expected if kind is SET and isinstance(actual, list) else actual == expected


LOOPS = [". ", "! ", "<think>", "so\n", "answer ", "answer:\n", "\\boxed{", "I can't ", "- ", "[", "5 "]
LOOPS += ["I can't compute by hand ", "I decline by hand ", ". Answer: 5 ", "[1, 2] ", "x = 5, so "]
LOOPS += ["I can help with math, but not by hand ", "5 squarings and 2 ", "(7 total ", "\u2003", "convergent "]
LOOPS += [": answer: ", "x answer:2 ", "answer is ", "1/2 + ", "1-2 ", "<answer>"]
LOOPS += ["2(3 + 4)", "5 times ", "(or 11) ", "if x is 5, ", "we will not "]
LOOPS += [r"\boxed{5} or ", "<answer>5</answer> or ", "5! + "]


def test_dense_markers_only_read_the_last_statement() -> None:
  text = ". Answer: 3 " * 90_000 + ". Answer: 5"
  started = time.perf_counter()
  assert extract_answer(text, INTEGER) == 5
  assert time.perf_counter() - started < 2


def test_excessive_nesting_is_not_an_answer() -> None:
  assert extract_answer("Answer: " + "[" * 500 + "1" + "]" * 500, SEQUENCE) is None


@pytest.mark.parametrize("unit", LOOPS)
@pytest.mark.parametrize("prefix", ["", "Answer: ", "answer"])
def test_a_model_stuck_in_a_loop_is_graded_quickly(core: list[Task], prefix: str, unit: str) -> None:
  """Linear patterns take milliseconds here. Quadratic ones took from 6 seconds to several minutes."""
  text = prefix + unit * (120_000 // len(unit))
  started = time.perf_counter()
  grade_response(core[0], text)
  for kind in CheckerKind:
    parse_answer(text, kind)
  assert time.perf_counter() - started < 2


def test_model_output_is_never_evaluated(tmp_path: Path) -> None:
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


WRAPPERS = ["{}", "**{}**", "`{}`", "${}$", "\\({}\\)", "$\\boxed{{{}}}$", "\\boxed{{{}}}.", "{} (mod 97)", "$x = {}$"]


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_every_core_answer_survives_common_notation(core: list[Task], wrapper: str) -> None:
  for task in core:
    forms = [str(task.answer)]
    if isinstance(task.answer, list) and not isinstance(task.answer[0], list):
      forms += [f"({str(task.answer)[1:-1]})", str(task.answer)[1:-1]]
    for form in forms:
      text = f"Some steps with 3 + 4 = 7.\n\nAnswer: {wrapper.format(form)}"
      assert grade_response(task, text).correct is True, text
