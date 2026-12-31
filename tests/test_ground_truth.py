"""Analytical ground-truth tests using the bundled equation-derived reference data."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.metrics import spectral_preservation
from spektrify.model import Cube
from spektrify.preprocess import make_step
from spektrify.reference_data import (
    load_reference_arrays,
    load_reference_dataset,
    reference_dataset_names,
    reference_manifest,
)


def test_reference_manifest_is_complete_and_has_known_values() -> None:
    assert set(reference_dataset_names()) == {
        "calibration",
        "binning",
        "smooth",
        "snv",
        "msc",
        "absorbance",
        "metrics",
        "envi",
    }
    manifest = reference_manifest()
    assert manifest["format_version"] == 1
    calibration = load_reference_arrays("calibration")
    # Hand-calculated corners, not values copied from the implementation.
    assert calibration["expected"][0, 0, 0] == pytest.approx(0.0)
    assert calibration["expected"][0, 0, 1] == pytest.approx(0.1)
    assert calibration["expected"][2, 1, 1] == pytest.approx(0.3)
    with pytest.raises(KeyError, match="unknown reference dataset"):
        load_reference_dataset("not-a-dataset")


def test_calibration_matches_analytic_ground_truth() -> None:
    a = load_reference_arrays("calibration")
    out = make_step("calibrate", {"dark": a["dark"], "white": a["white"]})(Cube(a["input"]))
    np.testing.assert_allclose(out.data, a["expected"], rtol=0, atol=1e-6)


def test_binning_matches_exact_block_means_and_missing_value_truth() -> None:
    a = load_reference_arrays("binning")
    out = make_step("bin", {"factor": 2})(Cube(a["input"]))
    np.testing.assert_allclose(out.data, a["expected"], rtol=0, atol=1e-6)
    # The block contains 1, NaN, 3, Inf: its finite mean is exactly (1 + 3) / 2.
    invalid = make_step("bin", {"factor": 2})(Cube(a["invalid_input"]))
    np.testing.assert_allclose(invalid.data, a["invalid_expected"], rtol=0, atol=1e-6)


def test_savgol_reproduces_quadratic_and_its_derivative() -> None:
    a = load_reference_arrays("smooth")
    cube = Cube(a["input"], a["wavelengths"])
    smooth = make_step("smooth", {"window": 5, "order": 2})(cube)
    derivative = make_step("smooth", {"window": 5, "order": 2, "deriv": 1})(cube)
    np.testing.assert_allclose(smooth.data, a["expected"], rtol=0, atol=2e-5)
    np.testing.assert_allclose(derivative.data, a["derivative_expected"], rtol=0, atol=2e-5)


def test_snv_matches_proportional_spectrum_identity_and_flat_nan() -> None:
    a = load_reference_arrays("snv")
    out = make_step("snv", {})(Cube(a["input"]))
    np.testing.assert_allclose(out.data, a["expected"], rtol=0, atol=2e-5)
    flat = make_step("snv", {})(Cube(a["flat_input"]))
    assert np.isnan(flat.data).all()
    np.testing.assert_array_equal(np.isnan(flat.data), np.isnan(a["flat_expected"]))


def test_msc_recovers_the_constructed_reference_spectrum() -> None:
    a = load_reference_arrays("msc")
    out = make_step("msc", {"reference": a["reference"]})(Cube(a["input"]))
    np.testing.assert_allclose(out.data, a["expected"], rtol=0, atol=2e-5)


def test_msc_omits_missing_reference_bands_and_supports_strict_mode() -> None:
    full_reference = np.array([1.0, 2.0, 4.0, 3.0], dtype=np.float32)
    reference = full_reference.copy()
    reference[1] = np.nan
    data = (0.5 + 2.0 * full_reference).reshape(4, 1, 1)
    out = make_step("msc", {"reference": reference})(Cube(data))
    np.testing.assert_allclose(out.data, full_reference.reshape(4, 1, 1), atol=2e-5)
    with pytest.raises(ValueError, match="reference spectrum contains"):
        make_step("msc", {"reference": reference, "invalid": "raise"})(Cube(data))


def test_absorbance_matches_floor_limited_log_truth() -> None:
    a = load_reference_arrays("absorbance")
    out = make_step("absorbance", {})(Cube(a["input"]))
    np.testing.assert_allclose(out.data, a["expected"], rtol=0, atol=1e-6)
    assert out.data[-1, 0, 0] == pytest.approx(4.0)  # -log10(1e-4)


def test_metrics_match_scalar_python_reference_values() -> None:
    a = load_reference_arrays("metrics")
    report = spectral_preservation(a["reference"], a["processed"])
    for report_key, array_key in (
        ("rmse", "rmse"),
        ("mae", "mae"),
        ("relative_rmse", "relative_rmse"),
        ("correlation", "correlation"),
        ("spectral_angle", "angle"),
        ("reference_rms", "reference_rms"),
        ("valid_fraction", "valid_fraction"),
    ):
        np.testing.assert_allclose(report[report_key], a[array_key], rtol=0, atol=2e-5)
