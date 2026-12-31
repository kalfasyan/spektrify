"""Hand-calculated tests for the broader scientific validation metrics."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.metrics import (
    detection_scores,
    invalid_fraction,
    registration_error,
    stripe_energy,
)


def test_invalid_fraction_and_registration_error() -> None:
    assert invalid_fraction([1.0, np.nan, np.inf]) == pytest.approx(2 / 3)
    assert np.asarray(invalid_fraction([[1.0, np.nan], [np.inf, 2.0]], axis=0)).tolist() == [
        0.5,
        0.5,
    ]
    assert registration_error([3.0, 4.0], [0.0, 0.0]) == pytest.approx(np.sqrt(12.5))
    np.testing.assert_allclose(
        registration_error([[3.0, 4.0], [np.nan, 2.0]], [[0.0, 0.0], [0.0, 0.0]], axis=0),
        [3.0, np.sqrt(10.0)],
    )
    assert np.isnan(registration_error([np.nan], [1.0]))


def test_detection_scores_have_explicit_undefined_ratios() -> None:
    scores = detection_scores([1, 1, 0, 0], [1, 0, 1, 0])
    assert scores == {"precision": 0.5, "recall": 0.5, "f1": 0.5}
    empty = detection_scores([0, 0], [0, 0])
    assert all(np.isnan(value) for value in empty.values())
    with pytest.raises(ValueError, match="binary"):
        detection_scores([0, 2], [0, 1])


def test_stripe_energy_distinguishes_periodic_lines_from_a_flat_profile() -> None:
    flat = np.ones((20, 20), dtype=np.float32)
    striped = flat.copy()
    striped[:, ::2] += 1.0
    assert stripe_energy(flat) == pytest.approx(0.0)
    assert stripe_energy(striped) > 0.5
    assert np.isnan(stripe_energy(np.ones((2, 2))))
    with pytest.raises(ValueError, match="2-D"):
        stripe_energy(np.ones(3))
