"""Small exact-arithmetic helpers used by the task solvers. All inputs are toy-sized."""

from __future__ import annotations

from math import gcd
from random import Random

Point = tuple[int, int] | None  # None is the point at infinity


def is_prime(n: int) -> bool:
  return n > 1 and all(n % d for d in range(2, int(n**0.5) + 1))


def primes(low: int, high: int) -> list[int]:
  return [n for n in range(low, high) if is_prime(n)]


def coprime_to(rng: Random, modulus: int, low: int = 2, high: int | None = None) -> int:
  while True:
    value = rng.randrange(low, high or modulus)
    if gcd(value, modulus) == 1:
      return value


def multiplicative_order(g: int, m: int) -> int:
  value, order = g % m, 1
  while value != 1:
    value, order = value * g % m, order + 1
  return order


def ec_add(p: Point, q: Point, a: int, prime: int) -> Point:
  if p is None:
    return q
  if q is None:
    return p
  (x1, y1), (x2, y2) = p, q
  if x1 == x2 and (y1 + y2) % prime == 0:
    return None
  slope = (3 * x1 * x1 + a) * pow(2 * y1, -1, prime) if p == q else (y2 - y1) * pow(x2 - x1, -1, prime)
  x3 = (slope * slope - x1 - x2) % prime
  return x3, (slope * (x1 - x3) - y1) % prime


def ec_multiply(k: int, p: Point, a: int, prime: int) -> Point:
  result: Point = None
  while k:
    if k & 1:
      result = ec_add(result, p, a, prime)
    p, k = ec_add(p, p, a, prime), k >> 1
  return result


def ec_affine_points(a: int, b: int, prime: int) -> list[tuple[int, int]]:
  return [(x, y) for x in range(prime) for y in range(prime) if (y * y - x**3 - a * x - b) % prime == 0]


def random_curve(rng: Random, field_primes: list[int]) -> tuple[int, int, int, list[tuple[int, int]]]:
  """A nonsingular curve ``y^2 = x^3 + ax + b`` over a small prime field, with its affine points."""
  while True:
    prime = rng.choice(field_primes)
    a, b = rng.randrange(1, prime), rng.randrange(1, prime)
    if (4 * a**3 + 27 * b * b) % prime:
      points = ec_affine_points(a, b, prime)
      if len(points) >= 6:
        return prime, a, b, points
