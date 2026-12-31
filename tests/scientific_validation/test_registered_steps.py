"""Exact-output tests for the remaining registered preprocessing steps."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.model import Cube
from spektrify.preprocess import make_step


def test_clip_crop_and_bands_have_exact_outputs() -> None:
    data = np.arange(4 * 2 * 4, dtype=np.float32).reshape(4, 2, 4) - 3
    cube = Cube(data, np.array([400.0, 500.0, 600.0, 700.0]))
    clipped = make_step("clip", {"percentile": 50, "clip_negatives": True})(cube)
    for band in range(cube.n_bands):
        expected = np.maximum(data[band], 0)
        expected = np.minimum(expected, np.percentile(expected, 50))
        np.testing.assert_allclose(clipped.data[band], expected)
    cropped = make_step("crop", {"x0": 1, "x1": 3, "y1": 1})(cube)
    np.testing.assert_array_equal(cropped.data, data[:, :1, 1:3])
    selected = make_step("bands", {"start": 1, "stop": 3})(cube)
    np.testing.assert_array_equal(selected.data, data[1:3])
    np.testing.assert_array_equal(selected.wavelengths, [500.0, 600.0])


def test_whitebalance_exact_gains_and_invalid_reference() -> None:
    data = np.ones((2, 1, 2), dtype=np.float32)
    data[0] = 2.0
    data[1] = 4.0
    cube = Cube(data)
    patched = make_step("whitebalance", {})(cube)
    np.testing.assert_allclose(patched.data, np.ones_like(data))

    for bad in (np.nan, np.inf, -np.inf, 0.0, -1.0, 1e-13):
        invalid = make_step(
            "whitebalance", {"method": "reference", "reference": np.array([bad, 4.0])}
        )(cube)
        assert np.isnan(invalid.data[0]).all()
        np.testing.assert_allclose(invalid.data[1], np.ones((1, 2)))
    for target in (np.nan, np.inf, -np.inf, -1.0):
        with pytest.raises(ValueError, match="target"):
            make_step("whitebalance", {"target": target})(cube)
