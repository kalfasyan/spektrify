"""Regression tests for invalid spectra in summary and peak-wavelength maps."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.compute import create_analyzer
from spektrify.model import Cube
from spektrify.preprocess import references


def test_argmax_ignores_invalid_bands_and_marks_all_invalid_pixels() -> None:
    data = np.array(
        [
            [[np.nan, 1.0], [np.nan, 1.0]],
            [[np.nan, 2.0], [np.inf, 3.0]],
            [[np.nan, 0.0], [2.0, 3.0]],
        ],
        dtype=np.float32,
    )
    cube = Cube(data, np.array([400.0, 500.0, 600.0]))
    analyzer = create_analyzer(cube)
    peaks = analyzer.summary_map("argmax")
    assert peaks.shape == (2, 2)
    assert peaks.dtype == np.float32
    assert np.isnan(peaks[0, 0])
    assert peaks[0, 1] == 500.0
    assert peaks[1, 0] == 600.0  # Inf is invalid, not a peak
    assert peaks[1, 1] == 500.0  # first wavelength wins a finite tie
    maxima = analyzer.summary_map("max")
    assert np.isnan(maxima[0, 0])
    assert maxima[1, 0] == 2.0


def test_reference_average_and_gradient_treat_infinity_as_invalid() -> None:
    reference = np.array(
        [[[1.0, np.inf], [3.0, 4.0]], [[2.0, 2.0], [np.nan, 4.0]]], dtype=np.float32
    )
    cube = Cube(np.zeros((2, 1, 1), dtype=np.float32))
    averaged = references.spectrum(reference, cube)
    assert averaged[0] == pytest.approx(8 / 3)
    assert averaged[1] == pytest.approx(8 / 3)

    analyzer = create_analyzer(Cube(np.full((2, 1, 1), np.nan, dtype=np.float32)))
    assert np.isnan(analyzer.mean_spectrum).all()
    gradient_cube = Cube(np.array([[[1.0, np.inf]], [[3.0, 4.0]]], dtype=np.float32))
    gradient = create_analyzer(gradient_cube).spectral_gradient()
    assert gradient[0, 0] == 2.0
    assert np.isnan(gradient[0, 1])
