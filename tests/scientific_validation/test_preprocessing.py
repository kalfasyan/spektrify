"""End-to-end scientific validation on deterministic synthetic cubes."""

from __future__ import annotations

import numpy as np

from spektrify.compute import create_analyzer
from spektrify.metrics import (
    detection_scores,
    registration_error,
    spectral_preservation,
    stripe_energy,
)
from spektrify.model import Cube
from spektrify.preprocess import _ops as ops
from spektrify.preprocess import make_step

from .synthetic import make_cube


def test_destripe_reduces_line_energy_and_preserves_spectra() -> None:
    cube, clean = make_cube(stripes=True)
    before = stripe_energy(cube.data[0])
    out = make_step("destripe", {"window": 5})(cube)
    after = stripe_energy(out.data[0])
    assert after < before * 0.5
    correlation = np.nanmedian(spectral_preservation(clean, out.data)["correlation"])
    assert correlation > 0.9


def test_alignment_recovers_planted_integer_shifts() -> None:
    cube, clean = make_cube()
    shifts = np.array([[0.0 if i == 0 else (i % 3) - 1, 0.0] for i in range(cube.n_bands)])
    data = np.stack([ops.shift_image(clean[0], float(dx), 0.0) for dx, _ in shifts])
    out = make_step("align", {"reference": 0, "max_shift": 3})(Cube(data, cube.axis))
    estimated = np.asarray(out.meta["align_shifts"])
    assert registration_error(estimated, shifts) < 0.35


def test_badpixels_invalid_policy_preserves_or_repairs_explicitly() -> None:
    cube, _ = make_cube(dead_pixels=True, missing_bands=True)
    preserved = make_step("badpixels", {"lines": False, "fix_nan": False})(cube)
    assert np.isnan(preserved.data[1, 3, 4])
    assert np.isnan(preserved.data[-1, 0, 0])
    repaired = make_step("badpixels", {"lines": False, "fix_nan": True})(cube)
    assert np.isfinite(repaired.data[1, 3, 4])
    assert np.isfinite(repaired.data[-1, :2, :2]).any()


def test_rx_detects_a_planted_spectral_anomaly() -> None:
    cube, clean = make_cube()
    data = clean.copy()
    data[:, 4, 5] += 2.0 * np.exp(-(((cube.axis - 650.0) / 8.0) ** 2))
    analyzer = create_analyzer(Cube(data, cube.axis))
    scores = analyzer.rx(k=2)
    median = np.nanmedian(scores)
    threshold = median + 6 * 1.4826 * np.nanmedian(np.abs(scores - median))
    predicted = scores > threshold
    truth = np.zeros(scores.shape, dtype=bool)
    truth[4, 5] = True
    assert predicted[4, 5]
    assert detection_scores(truth, predicted)["recall"] == 1.0
