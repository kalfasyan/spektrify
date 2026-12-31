"""Wavelength and independent SciPy validation for Savitzky-Golay filtering."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.model import Cube
from spektrify.preprocess import make_step


def _polynomial_cube(wavelengths: np.ndarray) -> Cube:
    x = np.arange(wavelengths.size, dtype=np.float64)
    y = 3.0 + 2.0 * x - 0.5 * x**2
    return Cube(y.astype(np.float32).reshape(-1, 1, 1), wavelengths)


def test_nonuniform_or_nonmonotonic_wavelengths_are_rejected() -> None:
    for wavelengths in (
        np.array([400.0, 410.0, 430.0, 470.0, 520.0]),
        np.array([400.0, 400.0, 420.0, 440.0, 460.0]),
        np.array([400.0, 420.0, 410.0, 440.0, 460.0]),
        np.array([400.0, np.nan, 420.0, 440.0, 460.0]),
    ):
        with pytest.raises(ValueError, match="wavelength"):
            make_step("smooth", {"window": 5, "order": 2})(_polynomial_cube(wavelengths))


def test_wavelength_length_mismatch_is_not_silently_discarded() -> None:
    with pytest.raises(ValueError, match="wavelength"):
        Cube(np.ones((3, 1, 1), dtype=np.float32), np.array([400.0, 500.0]))


def test_uniform_filter_matches_scipy_reference() -> None:
    scipy_signal = pytest.importorskip("scipy.signal")
    wavelengths = np.linspace(400.0, 600.0, 9)
    cube = _polynomial_cube(wavelengths)
    expected = 3.0 + 2.0 * np.arange(9) - 0.5 * np.arange(9) ** 2
    for derivative in (0, 1, 2):
        actual = make_step("smooth", {"window": 5, "order": 2, "deriv": derivative})(cube).data[
            :, 0, 0
        ]
        reference = scipy_signal.savgol_filter(
            expected, 5, 2, deriv=derivative, delta=25.0, mode="interp"
        )
        np.testing.assert_allclose(actual, reference, rtol=2e-5, atol=2e-5)
