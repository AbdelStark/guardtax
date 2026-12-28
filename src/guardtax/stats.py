"""Cluster-aware inference in plain Python.

Families from one template share wording and method, so they are not independent observations. A guardrail that reacts
to a phrase reacts to it in every family that uses it. Resampling whole templates keeps intervals honest about that.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from random import Random
from statistics import fmean, pstdev

#: Two-sided 5% test at 80% power, in standard errors.
_MDE_MULTIPLIER = 1.96 + 0.84


def unseen_share(clusters: int) -> float:
  """The largest share of all similar clusters that could differ although none of ``clusters`` did, at 95% confidence.

  A bootstrap cannot show this. Resampling identical values gives an interval without width, which looks like certainty.
  """
  return float(1 - 0.05 ** (1 / clusters))


@dataclass(frozen=True)
class Estimate:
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

  ``mde`` is the smallest true effect this design would detect with 80% power, given the observed noise. It is ``None``
  when every cluster agrees exactly, because then the data say nothing about noise. The interval has no width in that
  case and must not be read as certainty; see ``unseen_share``.
  """
  clusters: dict[Hashable, list[float]] = defaultdict(list)
  for cluster, value in observations:
    clusters[cluster].append(value)
  if not clusters:
    return None
  sums = [(sum(values), len(values)) for values in clusters.values()]
  total = sum(s for s, _ in sums)
  families = sum(n for _, n in sums)

  rng = Random(seed)
  means = []
  for _ in range(resamples):
    draw = rng.choices(sums, k=len(sums))
    means.append(sum(s for s, _ in draw) / sum(n for _, n in draw))
  means.sort()

  tolerance = 1e-12
  extreme = 0
  for _ in range(resamples):
    signs = rng.getrandbits(len(sums))
    flipped = sum(s if signs >> i & 1 else -s for i, (s, _) in enumerate(sums))
    extreme += abs(flipped) >= abs(total) - tolerance

  spread = pstdev(means, fmean(means))
  return Estimate(
    value=total / families,
    low=means[int(0.025 * resamples)],
    high=means[min(int(0.975 * resamples), resamples - 1)],
    p_value=(extreme + 1) / (resamples + 1),
    mde=_MDE_MULTIPLIER * spread if spread > tolerance else None,
    families=families,
    clusters=len(sums),
  )
