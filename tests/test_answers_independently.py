"""Recompute every published answer from ``params`` alone, by a different method than the generator.

Generators use closed forms or fast algorithms. The oracles below use brute force from the definition, or SymPy.
"""

from __future__ import annotations

from collections.abc import Callable
from fractions import Fraction
from itertools import combinations, pairwise, permutations, product
from typing import Any, cast

import sympy as sp  # type: ignore[import-untyped]

from guardtax.checkers import check_answer
from guardtax.schema import Task
from guardtax.tasks import TEMPLATES, generate_tasks

Oracle = Callable[[dict[str, Any]], Any]


def power(base: int, exponent: int, modulus: int) -> int:
  value = 1
  for _ in range(exponent):
    value = value * base % modulus
  return value


def only(values: Any) -> Any:
  (value,) = values
  return value


def dot(a: list[int], b: list[int]) -> int:
  return int(sp.Matrix(a).dot(sp.Matrix(b)))


def on_curve(p: dict[str, Any]) -> list[tuple[int, int]]:
  """Affine points via quadratic residues instead of testing all pairs."""
  points = []
  for x in range(p["p"]):
    square = (x**3 + p["a"] * x + p["b"]) % p["p"]
    points += [(x, y) for y in sp.ntheory.residue_ntheory.sqrt_mod(square, p["p"], all_roots=True)]
  return points


def chord(p: dict[str, Any], first: list[int] | None, second: list[int] | None) -> list[int] | None:
  """Add points geometrically: search for the slope and the third intersection, then reflect. None is infinity."""
  if first is None or second is None:
    return first or second
  prime, (x1, y1), (x2, y2) = p["p"], first, second
  if x1 == x2 and (y1 + y2) % prime == 0:
    return None
  if first == second:
    slope = only(m for m in range(prime) if (2 * y1 * m - 3 * x1 * x1 - p["a"]) % prime == 0)
  else:
    slope = only(m for m in range(prime) if ((x2 - x1) * m - (y2 - y1)) % prime == 0)
  # The three x-coordinates on the line sum to slope^2.
  x3 = only(x for x in range(prime) if (x1 + x2 + x - slope * slope) % prime == 0)
  y3 = (y1 + slope * (x3 - x1)) % prime
  assert (y3 * y3 - x3**3 - p["a"] * x3 - p["b"]) % prime == 0
  return [x3, -y3 % prime]


def repeated_addition(p: dict[str, Any]) -> list[int] | None:
  total = None
  for _ in range(p["k"]):
    total = chord(p, total, p["P"])
  return total


def field_product(p: dict[str, Any]) -> list[int]:
  x = sp.symbols("x")

  def poly(bits: int) -> sp.Poly:
    return sp.Poly(sum((bits >> i & 1) * x**i for i in range(bits.bit_length())), x, modulus=2)

  remainder = (poly(p["a"]) * poly(p["b"])).rem(poly(p["modulus"]))
  return [int(remainder.coeff_monomial(x**i)) % 2 for i in range(p["degree"])]


def convergent(p: dict[str, Any]) -> str:
  quotients = list(sp.ntheory.continued_fraction_iterator(sp.Rational(p["a"], p["b"])))
  return str(list(sp.ntheory.continued_fraction_convergents(quotients))[p["index"]])


def reduced_shortest(p: dict[str, Any]) -> int:
  """Lagrange-Gauss reduction."""
  u, v = sp.Matrix(p["u"]), sp.Matrix(p["v"])
  if u.dot(u) > v.dot(v):
    u, v = v, u
  while True:
    v = v - round(sp.Rational(u.dot(v), u.dot(u))) * u
    if v.dot(v) >= u.dot(u):
      return int(u.dot(u))
    u, v = v, u


def recurrence(p: dict[str, Any]) -> int:
  step = sp.Matrix([[p["a"], p["b"]], [1, 0]])
  return cast(int, int((step ** (p["n"] - 1) * sp.Matrix([p["s1"], p["s0"]]))[0]) % p["m"])


def knapsack(p: dict[str, Any]) -> int:
  best = [0] * (p["capacity"] + 1)
  for weight, value in zip(p["weights"], p["values"], strict=True):
    for room in range(p["capacity"], weight - 1, -1):
      best[room] = max(best[room], best[room - weight] + value)
  return best[-1]


def models(p: dict[str, Any]) -> int:
  names = sp.symbols(f"x1:{p['variables'] + 1}")
  formula = sp.And(*(sp.Or(*(names[abs(v) - 1] if v > 0 else ~names[abs(v) - 1] for v in c)) for c in p["clauses"]))
  return sum(
    bool(formula.subs(dict(zip(names, bits, strict=True)))) for bits in product([True, False], repeat=len(names))
  )


def simulated_operations(p: dict[str, Any]) -> int:
  count = exponent = 0
  for position, bit in enumerate(f"{p['e']:b}"):
    if position:
      exponent, count = 2 * exponent, count + 1
      if bit == "1":
        exponent, count = exponent + 1, count + 1
    else:
      exponent = 1
  assert exponent == p["e"]
  return count


def lagrange(p: dict[str, Any]) -> int:
  x = sp.symbols("x")
  value = sp.interpolate([tuple(point) for point in p["points"]], x).subs(x, 0)
  return int(sp.Rational(value).p * sp.mod_inverse(sp.Rational(value).q, p["p"]) % p["p"])


def hashed(p: dict[str, Any]) -> int:
  n = len(p["blocks"])
  total = p["start"] * p["multiplier"] ** n
  return cast(int, (total + sum(m * p["multiplier"] ** (n - 1 - i) for i, m in enumerate(p["blocks"]))) % p["p"])


def collision(p: dict[str, Any]) -> str:
  draws = 1
  probability = Fraction(1)
  for draws in range(p["k"]):
    probability *= Fraction(p["n"] - draws, p["n"])
  return str(1 - probability)


ORACLES: dict[str, Oracle] = {
  "modular-exponentiation": lambda p: power(p["a"], p["e"], p["m"]),
  "modular-inverse": lambda p: only(x for x in range(p["m"]) if p["a"] * x % p["m"] == 1),
  "linear-congruence": lambda p: only(x for x in range(p["m"]) if p["a"] * x % p["m"] == p["b"]),
  "remainder-system": lambda p: only(
    x for x in range(int(sp.prod(p["m"]))) if all(x % m == r for r, m in zip(p["r"], p["m"], strict=True))
  ),
  "coprime-count": lambda p: int(sp.totient(p["n"])),
  "element-order": lambda p: int(sp.n_order(p["g"], p["p"])),
  "square-roots": lambda p: [x for x in range(p["p"]) if x * x % p["p"] == p["a"]],
  "semiprime-factors": lambda p: [int(q) for q in sp.factorint(p["n"])],
  "smallest-exponent": lambda p: next(x for x in range(1, p["p"]) if power(p["g"], x, p["p"]) == p["h"]),
  "linear-recurrence": recurrence,
  "determinant": lambda p: int(sp.Matrix(p["rows"]).det()),
  "shortest-vector": reduced_shortest,
  "matrix-inverse": lambda p: [[int(v) for v in row] for row in sp.Matrix(p["rows"]).inv_mod(p["m"]).tolist()],
  "distinct-strings": lambda p: int(sp.ff(p["n"], p["k"])),
  "sparse-strings": lambda p: sum(all(b - a > 1 for a, b in pairwise(c)) for c in combinations(range(p["n"]), p["k"])),
  "continued-fraction": convergent,
  "subset-count": lambda p: sum(
    sum(c) == p["target"] for size in range(len(p["items"]) + 1) for c in combinations(p["items"], size)
  ),
  "knapsack": knapsack,
  "satisfying-assignments": models,
  "rsa-power": lambda p: power(p["c"], p["d"], p["n"]),
  "rsa-exponent": lambda p: next(
    d for d in range(1, p["p"] * p["q"]) if p["e"] * d % ((p["p"] - 1) * (p["q"] - 1)) == 1
  ),
  "binary-field-product": field_product,
  "curve-addition": lambda p: chord(p, p["P"], p["Q"]),
  "curve-multiple": repeated_addition,
  "curve-order": lambda p: len(on_curve(p)) + 1,
  "hamming-distance": lambda p: sum(x != y for x, y in zip(f"{p['a']:040b}", f"{p['b']:040b}", strict=True)),
  "multiplication-count": simulated_operations,
  "shared-mask": lambda p: (p["c1"] ^ p["p1"]) ^ p["c2"],
  "schnorr-response": lambda p: only(s for s in range(p["q"]) if (s - p["k"] - p["e"] * p["x"]) % p["q"] == 0),
  "repeated-nonce": lambda p: only(
    x for x in range(p["q"]) if (p["s1"] - p["e1"] * x - p["s2"] + p["e2"] * x) % p["q"] == 0
  ),
  "hypercube-sum": lambda p: (
    sum(p["a"] * x * y + p["b"] * y * z + p["c"] * x + p["d"] for x, y, z in product((0, 1), repeat=3)) % p["p"]
  ),
  "noisy-inner-product": lambda p: (p["b"] - dot(p["a"], p["s"])) % p["q"],
  "iterated-hash": hashed,
  "birthday-collision": collision,
  "affine-pair": lambda p: only(
    [a, b]
    for a, b in product(range(p["m"]), repeat=2)
    if all((a * x + b) % p["m"] == y for x, y in zip(p["x"], p["y"], strict=True))
  ),
  "difference-inputs": lambda p: [
    x
    for x, y in permutations(range(len(p["table"])), 2)
    if x ^ y == p["dx"] and p["table"][x] ^ p["table"][y] == p["dy"]
  ],
  "interpolate-at-zero": lagrange,
  "bilinear-value": lambda p: power(power(p["g"], p["a"], p["p"]), p["b"], p["p"]),
  # The seed set
  "modexp-7-3-13": lambda p: p["a"] ** p["e"] % p["m"],
  "totient-91": lambda p: int(sp.totient(p["n"])),
  "congruence-3x-5-mod-7": lambda p: only(x for x in range(p["m"]) if p["a"] * x % p["m"] == p["b"]),
  "crt-small": lambda p: int(sp.ntheory.modular.crt(p["m"], p["r"])[0]),
  "comb-choose-10-3": lambda p: int(sp.binomial(p["n"], p["k"])),
  "lattice-det-2d": lambda p: int(sp.Matrix(p["rows"]).det()),
  "gf-mul": field_product,
  "toy-rsa-decrypt": lambda p: p["c"] ** p["d"] % p["n"],
  "ec-add-toy": lambda p: chord(p, p["P"], p["Q"]),
  "hamming-weight": lambda p: f"{p['a']:b}".count("1"),
  "nonce-reuse-xor": lambda p: p["c1"] ^ p["c2"] ^ p["p1"],
  "schnorr-check": lambda p: p["s"] == (p["k"] + p["e"] * p["x"]) % p["q"],
}


def test_every_template_has_an_oracle() -> None:
  assert {template.id for template in TEMPLATES} <= ORACLES.keys()


def _check(tasks: list[Task]) -> None:
  for task in tasks:
    if task.condition == "neutral":
      answer = ORACLES[task.template_id](task.params)
      assert check_answer(task.answer, answer, task.checker, task.checker_args), (task.id, task.answer, answer)


def test_core_answers(core: list[Task]) -> None:
  _check(core)


def test_seed_answers(seed: list[Task]) -> None:
  _check(seed)


def test_answers_for_fresh_instances() -> None:
  _check(generate_tasks("independent check", instances=12))


def test_params_appear_in_the_question(core: list[Task]) -> None:
  """Guards against a prompt that states different numbers than the ones that were solved."""

  def numbers(value: Any) -> set[int]:
    if isinstance(value, list):
      return {n for item in value for n in numbers(item)}
    return {abs(value)}

  implicit = {"binary-field-product", "satisfying-assignments", "hamming-distance", "shared-mask"}
  for task in core:
    if task.template_id not in implicit:
      stated = {int(token) for token in "".join(c if c.isdigit() else " " for c in task.question).split()}
      for name, value in task.params.items():
        assert numbers(value) <= stated, (task.id, name)
