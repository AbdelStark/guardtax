from __future__ import annotations

from random import Random

import pytest

from guardtax.stats import cluster_estimate, unseen_share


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


def test_interval_and_detectable_effect_of_a_known_case() -> None:
  """200 clusters, half of them 1. The standard error of the mean is 0.5 / sqrt(200)."""
  estimate = cluster_estimate([(i, float(i % 2)) for i in range(200)], resamples=10_000)
  assert estimate
  error = 0.5 / 200**0.5
  assert estimate.low == pytest.approx(0.5 - 1.96 * error, abs=0.006)
  assert estimate.high == pytest.approx(0.5 + 1.96 * error, abs=0.006)
  assert estimate.mde == pytest.approx(2.8 * error, rel=0.03)


def test_p_value_of_a_known_case() -> None:
  """Ten clusters differ, all in one direction. Only two of the 2^10 sign patterns are as extreme."""
  estimate = cluster_estimate([(i, float(i % 2)) for i in range(20)], resamples=20_000)
  assert estimate
  assert estimate.p_value == pytest.approx(2 / 2**10, abs=0.001)


def test_p_value_is_never_zero() -> None:
  estimate = cluster_estimate([(i, 1.0) for i in range(60)], resamples=99)
  assert estimate
  assert estimate.p_value == 0.01


def test_unseen_share() -> None:
  assert unseen_share(1) == pytest.approx(0.95)
  assert unseen_share(38) == pytest.approx(0.0758, abs=1e-4)
  assert (1 - unseen_share(38)) ** 38 == pytest.approx(0.05)


def test_calibration_when_a_guardrail_hits_few_templates() -> None:
  """An effect on 5% of templates. Intervals with a width are honest, and reports mark the ones without."""
  rng, truth, covered, without_width = Random(0), 0.05, 0, 0
  for _ in range(400):
    data = [(cluster, float(rng.random() < truth)) for cluster in range(38)]
    estimate = cluster_estimate(data, resamples=300, seed=rng.randrange(10**6))
    assert estimate
    if estimate.mde is None:
      without_width += 1
    else:
      covered += estimate.low <= truth <= estimate.high
  assert 0.08 <= without_width / 400 <= 0.21  # 0.95 ** 38 is 14%
  assert covered / (400 - without_width) >= 0.93


@pytest.mark.parametrize("count", [0, -1, True, 1.5])
def test_unseen_share_requires_real_clusters(count: int | float) -> None:
  with pytest.raises(ValueError, match="clusters"):
    unseen_share(count)  # type: ignore[arg-type]


@pytest.mark.parametrize("count", [-1, 0, 1, 39, True, 100.0])
def test_percentiles_need_enough_resamples(count: int | float) -> None:
  with pytest.raises(ValueError, match="resamples"):
    cluster_estimate([("a", 0.0), ("b", 1.0)], resamples=count)  # type: ignore[arg-type]


@pytest.mark.parametrize(
  "observation", [float("inf"), float("-inf"), float("nan"), True, pytest.param(10**500, id="huge"), "1.5", None]
)
def test_only_finite_observations_can_be_measured(observation: object) -> None:
  with pytest.raises(ValueError, match="finite"):
    cluster_estimate([("a", observation)], resamples=100)  # type: ignore[list-item]


def test_rejects_overflow_even_when_each_observation_is_finite() -> None:
  with pytest.raises(ValueError, match="scale"):
    cluster_estimate([(0, 1e308), (1, 1e308)], resamples=40)


def test_statistical_seeds_are_integers() -> None:
  with pytest.raises(ValueError, match="seed"):
    cluster_estimate([], seed=False)


def test_sign_flip_probabilities_for_zero_and_one_effective_cluster() -> None:
  # Zero totals stay zero across every sign choice. A single sign change preserves the absolute effect.
  no_effect = cluster_estimate([(0, -1.0), (0, 1.0), (1, 0.0)], resamples=100)
  assert no_effect
  assert no_effect.mde is None
  assert no_effect.p_value == 1
  sparse = cluster_estimate([(0, 1.0), (1, 0.0), (2, 0.0)], resamples=100)
  assert sparse
  assert sparse.p_value == 1
  assert sparse.mde is not None


def test_repeated_values_do_not_hide_between_cluster_heterogeneity() -> None:
  # If the Monte Carlo sample happens to have no width, do not claim identical templates.
  estimate = cluster_estimate([("same", 0.0), ("other", 1.0)], resamples=40, seed=13)
  assert estimate is not None
  assert estimate.mde is not None
  assert estimate.low < estimate.high


@pytest.mark.parametrize("scale", [1e-13, 1e-16, 1e-100, 1e-300, 1e90, 1e230])
def test_units_do_not_change_inference(scale: float) -> None:
  data = [(i, float(i % 3)) for i in range(20)]
  reference = cluster_estimate(data, resamples=500)
  scaled = cluster_estimate([(i, value * scale) for i, value in data], resamples=500)
  assert reference
  assert scaled
  assert scaled.p_value == reference.p_value
  assert reference.mde
  assert scaled.mde
  assert scaled.mde / scale == pytest.approx(reference.mde)
  assert scaled.low / scale == pytest.approx(reference.low)
  assert scaled.high / scale == pytest.approx(reference.high)


def test_identical_means_remain_degenerate_at_large_scale() -> None:
  estimate = cluster_estimate([(0, 3e90), (1, 2e90), (1, 4e90)], resamples=100)
  assert estimate
  assert estimate.mde is None


def test_unseen_share_stays_positive_for_large_counts() -> None:
  assert unseen_share(10**18) * 1e18 == pytest.approx(2.99573227)


def test_distinguishes_small_but_resolvable_template_differences() -> None:
  estimate = cluster_estimate([("a", 1.0), ("b", 1.0 + 1e-13)], resamples=500)
  assert estimate
  assert estimate.mde
  assert estimate.high > estimate.low


def test_sign_flip_preserves_small_terms_next_to_a_large_one() -> None:
  estimate = cluster_estimate([("a", 1.0), ("b", 1e-14)], resamples=2_000)
  # Only the two same-sign draws are as extreme as the observed sum.
  assert estimate
  assert estimate.p_value == pytest.approx(0.5, abs=0.05)
