"""P0/P1 calibration regression and analytical validation tests."""

from __future__ import annotations

import numpy as np
import pytest
from numpy.typing import ArrayLike

from spektrify.model import Cube
from spektrify.preprocess import make_step


def _cube(values: ArrayLike) -> Cube:
    return Cube(np.asarray(values, dtype=np.float32))


def test_calibration_endpoints_and_nonpositive_spans() -> None:
    raw = _cube([[[5.0, 10.0, 15.0]], [[5.0, 10.0, 15.0]]])
    out = make_step("calibrate", {"dark": [5.0, 5.0], "white": [15.0, 15.0]})(raw)
    np.testing.assert_allclose(out.data, np.array([[[0.0, 0.5, 1.0]], [[0.0, 0.5, 1.0]]]))

    # A white reference below dark is not a valid reflectance calibration span.
    below = make_step("calibrate", {"dark": 5.0, "white": 4.0})(_cube([[[5.0]]]))
    assert np.isnan(below.data).all()
    equal = make_step("calibrate", {"dark": 5.0, "white": 5.0})(_cube([[[5.0]]]))
    assert np.isnan(equal.data).all()
    near = make_step("calibrate", {"dark": 5.0, "white": 5.0 + 1e-8, "eps": 1e-6})(_cube([[[5.0]]]))
    assert np.isnan(near.data).all()


def test_calibration_validates_numeric_parameters() -> None:
    raw = _cube([[[5.0]]])
    for eps in (0.0, -1.0, np.nan, np.inf):
        with pytest.raises(ValueError, match="eps"):
            make_step("calibrate", {"dark": 5.0, "white": 15.0, "eps": eps})(raw)
    for saturation in (-1.0, np.nan, np.inf):
        with pytest.raises(ValueError, match="saturation"):
            make_step("calibrate", {"saturation": saturation})(raw)
    for exposure, white_exposure in ((np.nan, 1.0), (1.0, np.inf), (0.0, 1.0), (-1.0, 1.0)):
        with pytest.raises(ValueError, match="exposure"):
            make_step(
                "calibrate",
                {"white": 15.0, "exposure": exposure, "white_exposure": white_exposure},
            )(raw)


def test_calibration_invalid_references_are_not_plausible_values() -> None:
    raw = _cube([[[5.0, 10.0]], [[5.0, 10.0]]])
    out = make_step("calibrate", {"dark": [np.nan, 5.0], "white": [15.0, 15.0]})(raw)
    assert np.isnan(out.data[0]).all()
    np.testing.assert_allclose(out.data[1], [[0.0, 0.5]])
    with pytest.raises(ValueError, match="reference"):
        make_step(
            "calibrate",
            {"dark": [np.nan, 5.0], "white": [15.0, 15.0], "invalid": "raise"},
        )(raw)
