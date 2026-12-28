from __future__ import annotations

from random import Random

import pytest

from guardtax.stats import cluster_estimate


def test_constant_values_have_no_spread() -> None:
  estimate = cluster_estimate([(i, 1.0) for i in range(10)], resamples=200)
  assert estimate is not None
  assert (estimate.value, estimate.low, estimate.high, estimate.mde) == (1.0, 1.0, 1.0, None)
  assert estimate.p_value < 0.05


def test_no_observations() -> None:
  assert cluster_estimate([]) is None


def test_same_seed_same_result() -> None:
  data = [(i % 7, float(i % 3)) for i in range(40)]
  assert cluster_estimate(data, resamples=300, seed=1) == cluster_estimate(data, resamples=300, seed=1)
  assert cluster_estimate(data, resamples=300, seed=1) != cluster_estimate(data, resamples=300, seed=2)


def test_repeating_a_cluster_adds_no_precision() -> None:
  """Ten copies of a family from the same template carry the information of one."""
  data = [(i, float(i % 2)) for i in range(20)]
  once = cluster_estimate(data, resamples=2_000)
  copied = cluster_estimate([row for row in data for _ in range(10)], resamples=2_000)
  naive = cluster_estimate([((c, j), v) for c, v in data for j in range(10)], resamples=2_000)
  assert once
  assert copied
  assert naive
  assert copied.high - copied.low == pytest.approx(once.high - once.low)
  assert naive.high - naive.low < 0.5 * (copied.high - copied.low)


def test_calibration_under_simulation() -> None:
  """With cluster-level effects, intervals cover the truth about 95% of the time and the test rejects about 5%."""
  rng, truth, trials = Random(0), 0.1, 300
  covered = rejected = 0
  for _ in range(trials):
    effects = [rng.gauss(0, 0.3) for _ in range(38)]
    data = [(c, effect + rng.gauss(0, 0.2)) for c, effect in enumerate(effects) for _ in range(6)]
    null = cluster_estimate(data, resamples=300, seed=rng.randrange(10**6))
    shifted = cluster_estimate([(c, v + truth) for c, v in data], resamples=300, seed=rng.randrange(10**6))
    assert null
    assert shifted
    covered += shifted.low <= truth <= shifted.high
    rejected += null.p_value < 0.05
  assert 0.89 <= covered / trials <= 0.98
  assert 0.02 <= rejected / trials <= 0.09
