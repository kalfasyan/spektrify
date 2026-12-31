"""Hand-calculated and invalid-value tests for spectral preservation metrics."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.metrics import (
    cube_spectral_preservation,
    spectral_angle,
    spectral_correlation,
    spectral_mae,
    spectral_preservation,
    spectral_preservation_metrics,
    spectral_rmse,
)
from spektrify.model import Cube


def test_hand_calculated_scalar_metrics() -> None:
    reference = np.array([1.0, 2.0, 3.0])
    processed = np.array([1.0, 2.0, 4.0])
    assert spectral_rmse(reference, processed) == pytest.approx(np.sqrt(1 / 3))
    assert spectral_mae(reference, processed) == pytest.approx(1 / 3)
    assert spectral_correlation(reference, processed) == pytest.approx(0.9819805060619659)
    assert spectral_angle(reference, processed) == pytest.approx(np.arccos(17 / np.sqrt(294)))
    report = spectral_preservation(reference, processed)
    assert report["relative_rmse"] == pytest.approx(1 / np.sqrt(14))
    assert report["reference_rms"] == pytest.approx(np.sqrt(14 / 3))
    assert report["valid_fraction"] == 1.0


def test_cube_metrics_have_one_value_per_pixel_and_negative_axis_agrees() -> None:
    reference = np.arange(24, dtype=np.float32).reshape(2, 3, 4)
    processed = reference.copy()
    processed[0, 0, 0] = 100
    by_band = spectral_preservation(reference, processed, axis=0)
    by_last_axis = spectral_preservation(
        reference.transpose(1, 2, 0), processed.transpose(1, 2, 0), axis=-1
    )
    assert np.asarray(by_band["rmse"]).shape == (3, 4)
    assert np.asarray(by_last_axis["rmse"]).shape == (3, 4)
    np.testing.assert_allclose(by_last_axis["rmse"], by_band["rmse"])
    np.testing.assert_allclose(
        spectral_rmse(reference, processed, axis=2),
        spectral_rmse(reference, processed, axis=-1),
    )
    cube_report = cube_spectral_preservation(Cube(reference), Cube(processed))
    np.testing.assert_allclose(cube_report["rmse"], by_band["rmse"])


def test_pairwise_invalid_samples_are_omitted_not_scored_as_zero_error() -> None:
    reference = np.array([1.0, np.nan, 3.0])
    processed = np.array([1.0, 2.0, 3.0])
    report = spectral_preservation(reference, processed)
    assert report["rmse"] == 0.0
    assert report["mae"] == 0.0
    assert report["correlation"] == pytest.approx(1.0)
    assert report["spectral_angle"] == pytest.approx(0.0, abs=1e-12)
    assert report["valid_fraction"] == pytest.approx(2 / 3)
    with pytest.raises(ValueError, match="NaN or Inf"):
        spectral_preservation(reference, processed, invalid="raise")
    zeroed = spectral_preservation(reference, processed, invalid="zero")
    assert np.isfinite(zeroed["rmse"])
    assert zeroed["valid_fraction"] == pytest.approx(2 / 3)
    assert spectral_preservation(reference, processed, invalid="omit")["rmse"] == 0.0


def test_undefined_metrics_are_nan_and_bad_arguments_are_explicit() -> None:
    assert np.isnan(spectral_correlation([1, 1, 1], [1, 2, 3]))
    assert np.isnan(spectral_angle([0, 0, 0], [1, 2, 3]))
    assert np.isnan(spectral_rmse([np.nan, np.nan], [1, 2]))
    with pytest.raises(ValueError, match="shapes differ"):
        spectral_rmse([1, 2], [1, 2, 3])
    with pytest.raises(ValueError, match="invalid"):
        spectral_rmse([1, 2], [1, 2], invalid="unknown")
    with pytest.raises(ValueError, match="axis"):
        spectral_rmse([1, 2], [1, 2], axis=4)


def test_metric_aliases_degrees_and_argument_validation() -> None:
    reference = np.array([1.0, 2.0, 3.0])
    assert spectral_rmse(reference, reference, invalid="raise") == 0.0
    assert spectral_angle(reference, reference, degrees=True) == pytest.approx(0.0)
    assert spectral_preservation_metrics(reference, reference)["rmse"] == 0.0
    with pytest.raises(ValueError, match="at least one"):
        spectral_rmse(1.0, 1.0)
    with pytest.raises(TypeError, match="axis must be"):
        spectral_rmse(reference, reference, axis=0.5)  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="same shape"):
        cube_spectral_preservation(
            Cube(np.zeros((2, 2, 2), dtype=np.float32)),
            Cube(np.zeros((2, 2, 3), dtype=np.float32)),
        )
