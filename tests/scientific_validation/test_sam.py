"""Independent SAM identities and analyzer input-validation tests."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.compute import create_analyzer
from spektrify.model import Cube


def test_analyzer_sam_identities_zero_norm_and_partial_invalid() -> None:
    data = np.array(
        [
            [[1.0, 2.0, 0.0, -1.0, 0.0, 1.0]],
            [[0.0, 0.0, 1.0, 0.0, 0.0, np.nan]],
            [[0.0, 0.0, 0.0, 0.0, 0.0, 0.0]],
        ],
        dtype=np.float32,
    )
    cube = Cube(data, np.array([400.0, 500.0, 600.0]))
    analyzer = create_analyzer(cube)
    angles = analyzer.spectral_angle(np.array([1.0, 0.0, 0.0]))
    np.testing.assert_allclose(angles[0, :4], [0.0, 0.0, np.pi / 2, np.pi], atol=1e-5)
    assert np.isnan(angles[0, 4])  # zero vector
    assert angles[0, 5] == pytest.approx(0.0, abs=1e-5)  # one valid band is enough for SAM


def test_default_sam_with_no_complete_case_samples_is_nan() -> None:
    analyzer = create_analyzer(Cube(np.full((2, 1, 1), np.nan, dtype=np.float32)))
    assert np.isnan(analyzer.spectral_angle()).all()


def test_analyzer_sam_validates_reference_and_wavelengths() -> None:
    cube = Cube(np.ones((3, 1, 2), dtype=np.float32), np.array([400.0, 500.0, 600.0]))
    analyzer = create_analyzer(cube)
    with pytest.raises(ValueError, match="length"):
        analyzer.spectral_angle(np.array([1.0, 0.0]))
    with pytest.raises(ValueError, match="finite"):
        analyzer.spectral_angle(np.array([np.nan, 0.0, 0.0]))
    with pytest.raises(ValueError, match="wavelength"):
        analyzer.spectral_angle(
            np.array([1.0, 0.0, 0.0]), reference_wavelengths=np.array([400.0, 500.0])
        )
    with pytest.raises(ValueError, match="wavelength"):
        analyzer.spectral_angle(
            np.array([1.0, 0.0, 0.0]), reference_wavelengths=np.array([400.0, 500.0, 700.0])
        )
