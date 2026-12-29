"""Cluster-aware inference in plain Python.

Families from one template share wording and method, so they are not independent observations. A guardrail that reacts
to a phrase reacts to it in every family that uses it. Resampling whole templates keeps intervals honest about that.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from math import expm1, isclose, isfinite, log, ulp
from random import Random
from statistics import pstdev
from sys import float_info

#: Two-sided 5% test at 80% power, in standard errors.
_MDE_MULTIPLIER = 1.96 + 0.84
# At least one draw in each 2.5% tail. This is a numerical floor, not a publication recommendation.
MIN_RESAMPLES = 40


def unseen_share(clusters: int) -> float:
  """The largest share of all similar clusters that could differ although none of ``clusters`` did, at 95% confidence.

  A bootstrap cannot show this. Resampling identical values gives an interval without width, which looks like certainty.
  """
  if type(clusters) is not int or clusters < 1:
    raise ValueError("clusters must be a positive integer.")
  return -expm1(log(0.05) * (1 / clusters))


@dataclass(frozen=True)
class Estimate:
  """Family mean, percentile interval, two-sided sign-flip test and approximate detectable effect."""

  value: float
  low: float
  high: float
  p_value: float
  mde: float | None
  families: int
  clusters: int


def cluster_estimate(
  observations: Iterable[tuple[Hashable, float]], *, resamples: int = 10_000, seed: int = 0
) -> Estimate | None:
  """Mean of per-family values with a 95% cluster bootstrap interval and a cluster sign-flip p-value.

  Supply a finite value per family, its template ID, an integer seed and at least 40 resamples. Empty input
  gives None. The detectable effect approximates 80% power using the bootstrap standard error. Identical
  cluster means supply no noise estimate, so mde is None and the interval must not be read as certainty.
  """
  if type(resamples) is not int or resamples < MIN_RESAMPLES:
    raise ValueError(f"Use at least {MIN_RESAMPLES} integer resamples for a 95% interval.")
  if type(seed) is not int:
    raise ValueError("Use an integer seed for reproducible resampling.")
  clusters: dict[Hashable, list[float]] = defaultdict(list)
  for cluster, value in observations:
    if type(value) not in (int, float) or not -float_info.max <= value <= float_info.max:
      raise ValueError("Use finite numeric observations, one per family.")
    clusters[cluster].append(float(value))
  if not clusters:
    return None
  sums = [(sum(values), len(values)) for values in clusters.values()]
  # A draw may repeat the largest cluster every time. Raw provider units should be rescaled to rates.
  largest = max(abs(s) for s, _ in sums)
  if not isfinite(largest * len(sums)):
    raise ValueError("Cluster sums can overflow. Rescale the observations before resampling.")
  total = sum(s for s, _ in sums)
  families = sum(n for _, n in sums)
  nonzero = [(i, s) for i, (s, _) in enumerate(sums) if s]
  if not nonzero:
    # Every possible resample and sign flip has exactly the same total.
    return Estimate(0.0, 0.0, 0.0, 1.0, None, families, len(sums))

  rng = Random(seed)
  means = []
  balanced = len({n for _, n in sums}) == 1
  for _ in range(resamples):
    draw = rng.choices(sums, k=len(sums))
    count = families if balanced else sum(n for _, n in draw)
    means.append(sum(s for s, _ in draw) / count)
  means.sort()

  extreme = resamples
  # Budget one rounding unit per template so the tie rule scales with the observed values.
  tolerance = ulp(largest) * len(sums)
  if len(nonzero) > 1 and abs(total) > tolerance:
    extreme = 0
    for _ in range(resamples):
      # Use the original bit positions so skipping zero terms preserves seeded results.
      signs = rng.getrandbits(len(sums))
      flipped = sum(s if signs >> i & 1 else -s for i, s in nonzero)
      extreme += abs(flipped) >= abs(total) - tolerance

  template_means = [s / n for s, n in sums]
  # Rounding within a template scales with its number of families.
  uniform = isclose(min(template_means), max(template_means), rel_tol=float_info.epsilon * max(n for _, n in sums))
  # Let pstdev compute its own center so squaring a tiny or large deviation cannot lose the variance.
  spread = 0.0 if uniform else pstdev(means)
  if not uniform and not spread:
    raise ValueError("Bootstrap draws missed the observed variation. Increase --resamples.")
  return Estimate(
    value=total / families,
    low=means[int(0.025 * resamples)],
    high=means[min(int(0.975 * resamples), resamples - 1)],
    p_value=(extreme + 1) / (resamples + 1),
    mde=None if uniform else _MDE_MULTIPLIER * spread,
    families=families,
    clusters=len(sums),
  )
