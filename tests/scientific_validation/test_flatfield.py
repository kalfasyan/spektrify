"""Flat-field gain validation and analytical illumination tests."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.model import Cube
from spektrify.preprocess import make_step


def test_nonpositive_or_invalid_gain_is_nan_not_amplified() -> None:
    cube = Cube(np.ones((1, 2, 2), dtype=np.float32))
    for frame in (
        np.zeros((1, 2, 2), dtype=np.float32),
        -np.ones((1, 2, 2), dtype=np.float32),
        np.full((1, 2, 2), np.nan, dtype=np.float32),
        np.full((1, 2, 2), np.inf, dtype=np.float32),
    ):
        out = make_step("flatfield", {"frame": frame})(cube)
        assert np.isnan(out.data).all()
    partial = make_step(
        "flatfield", {"frame": np.array([[[1.0, 0.0], [1.0, 1.0]]], dtype=np.float32)}
    )(cube)
    assert np.isnan(partial.data[0, 0, 1])
    assert np.isfinite(partial.data[0, 0, 0])


def test_min_gain_is_validated_and_low_positive_gain_is_floored() -> None:
    cube = Cube(np.ones((1, 2, 2), dtype=np.float32))
    for min_gain in (0.0, -0.1, np.nan, np.inf, 1.1):
        with pytest.raises(ValueError, match="min_gain"):
            make_step("flatfield", {"min_gain": min_gain})(cube)
    frame = np.array([[[1e-9, 1.0], [1.0, 1.0]]], dtype=np.float32)
    out = make_step("flatfield", {"frame": frame, "min_gain": 0.05})(cube)
    assert out.data[0, 0, 0] == pytest.approx(20.0)
    assert np.isfinite(out.data).all()
