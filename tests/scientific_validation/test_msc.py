"""MSC missing-data, degeneracy, and analytical scatter-correction tests."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.model import Cube
from spektrify.preprocess import make_step


def test_msc_fit_uses_finite_bands_and_preserves_invalid_positions() -> None:
    reference = np.array([1.0, 2.0, 4.0, 3.0], dtype=np.float32)
    data = (0.5 + 2.0 * reference).reshape(4, 1, 1).copy()
    data[1, 0, 0] = np.nan
    out = make_step("msc", {"reference": reference, "min_valid_bands": 3})(Cube(data))
    assert np.isnan(out.data[1, 0, 0])
    np.testing.assert_allclose(out.data[[0, 2, 3], 0, 0], reference[[0, 2, 3]], atol=2e-5)

    insufficient = make_step("msc", {"reference": reference, "min_valid_bands": 4})(Cube(data))
    assert np.isnan(insufficient.data).all()


def test_msc_rejects_degenerate_fits_and_never_zeroes_missing_reference() -> None:
    reference = np.array([1.0, np.nan, 4.0, 3.0], dtype=np.float32)
    full_reference = np.array([1.0, 2.0, 4.0, 3.0], dtype=np.float32)
    data = (0.5 + 2.0 * full_reference).reshape(4, 1, 1)
    # Zero substitution would change the fit; missing reference bands must simply be omitted.
    out = make_step("msc", {"reference": reference, "invalid": "zero"})(Cube(data))
    np.testing.assert_allclose(out.data, full_reference.reshape(4, 1, 1), atol=2e-5)

    with pytest.raises(ValueError, match="flat"):
        make_step("msc", {"reference": np.ones(4, dtype=np.float32)})(Cube(data))
    with pytest.raises(ValueError, match="min_valid_bands"):
        make_step("msc", {"reference": reference, "min_valid_bands": 1})(Cube(data))
