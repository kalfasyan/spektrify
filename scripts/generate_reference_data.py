#!/usr/bin/env python3
"""Regenerate the analytic scientific reference datasets shipped with spektrify.

This script deliberately uses only NumPy and the Python standard library.  Expected values are
computed from the equations in reference_data/README.md, not by calling spektrify algorithms.
Run from the repository root with ``python scripts/generate_reference_data.py``.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "spektrify" / "reference_data"


def _arrays() -> dict[str, np.ndarray]:
    a: dict[str, np.ndarray] = {}

    # Dark/white calibration: (raw - dark) / (white - dark), independently per band.
    calibration_input = np.array(
        [[[10, 20], [30, 40]], [[20, 30], [40, 50]], [[30, 40], [50, 60]]],
        dtype=np.float32,
    )
    dark = np.array([10, 20, 30], dtype=np.float32)
    white = np.array([110, 120, 130], dtype=np.float32)
    a.update(
        calibration_input=calibration_input,
        calibration_dark=dark,
        calibration_white=white,
        calibration_expected=(calibration_input - dark[:, None, None])
        / (white - dark)[:, None, None],
    )

    # Exact 2x2 block averages, plus a missing-value block (NaN and Inf are both missing).
    binning_input = np.arange(16, dtype=np.float32).reshape(1, 4, 4)
    a.update(
        binning_input=binning_input,
        binning_expected=np.array([[[2.5, 4.5], [10.5, 12.5]]], dtype=np.float32),
        binning_invalid_input=np.array([[[1.0, np.nan], [3.0, np.inf]]], dtype=np.float32),
        binning_invalid_expected=np.array([[[2.0]]], dtype=np.float32),
    )

    # A quadratic is reproduced exactly by a order-2 Savitzky-Golay filter, including edges.
    x = np.arange(9, dtype=np.float64)
    wavelengths = 400.0 + 25.0 * x
    y = 3.0 + 2.0 * x - 0.5 * x**2
    smooth_input = y.astype(np.float32).reshape(9, 1, 1)
    a.update(
        smooth_input=smooth_input,
        smooth_wavelengths=wavelengths,
        smooth_expected=smooth_input.copy(),
        smooth_derivative_expected=((2.0 - x) / 25.0).astype(np.float32).reshape(9, 1, 1),
    )

    # SNV of [1, 2, 3] and [2, 4, 6] is the same zero-mean/unit-population-std spectrum.
    snv_input = np.array([[[1.0, 2.0]], [[2.0, 4.0]], [[3.0, 6.0]]], dtype=np.float32)
    snv_one = (np.array([1.0, 2.0, 3.0]) - 2.0) / np.std([1.0, 2.0, 3.0])
    a.update(
        snv_input=snv_input,
        snv_expected=np.stack([snv_one, snv_one], axis=1).astype(np.float32).reshape(3, 1, 2),
        snv_flat_input=np.ones((3, 1, 1), dtype=np.float32),
        snv_flat_expected=np.full((3, 1, 1), np.nan, dtype=np.float32),
    )

    # MSC: each pixel is a + b * reference; correction must recover the reference exactly.
    msc_reference = np.array([1.0, 2.0, 4.0, 3.0], dtype=np.float32)
    offsets = np.array([0.5, -0.2], dtype=np.float32)
    gains = np.array([2.0, 0.5], dtype=np.float32)
    msc_input = offsets[None, :] + gains[None, :] * msc_reference[:, None]
    a.update(
        msc_input=msc_input.reshape(4, 1, 2),
        msc_reference=msc_reference,
        msc_expected=np.broadcast_to(msc_reference[:, None, None], (4, 1, 2)).copy(),
    )

    # Absorbance with the documented 1e-4 floor, including a zero reflectance sample.
    absorbance_input = np.array([0.01, 0.1, 0.5, 1.0, 0.0], dtype=np.float32).reshape(5, 1, 1)
    a.update(
        absorbance_input=absorbance_input,
        absorbance_expected=(-np.log10(np.maximum(absorbance_input, 1e-4))).astype(np.float32),
    )

    # Metric truth values, calculated with scalar Python math (not spektrify.metrics).
    ref0 = np.array([1.0, 2.0, 3.0])
    proc0 = np.array([1.0, 2.0, 4.0])
    ref1 = np.array([2.0, 4.0, 6.0])
    proc1 = ref1.copy()
    ref = np.stack([ref0, ref1], axis=1).reshape(3, 1, 2)
    proc = np.stack([proc0, proc1], axis=1).reshape(3, 1, 2)

    def scalar_metrics(r: np.ndarray, p: np.ndarray) -> dict[str, float]:
        error = r - p
        rmse = math.sqrt(float(np.mean(error**2)))
        mae = float(np.mean(np.abs(error)))
        rms = math.sqrt(float(np.mean(r**2)))
        r_center = r - r.mean()
        p_center = p - p.mean()
        correlation = float(
            np.dot(r_center, p_center)
            / np.sqrt(np.dot(r_center, r_center) * np.dot(p_center, p_center))
        )
        angle = math.acos(float(np.dot(r, p) / (np.linalg.norm(r) * np.linalg.norm(p))))
        return {
            "rmse": rmse,
            "mae": mae,
            "relative_rmse": rmse / rms,
            "correlation": correlation,
            "angle": angle,
            "reference_rms": rms,
            "valid_fraction": 1.0,
        }

    m0, m1 = scalar_metrics(ref0, proc0), scalar_metrics(ref1, proc1)
    a.update(
        metrics_reference=ref,
        metrics_processed=proc,
        metrics_rmse=np.array([[m0["rmse"], m1["rmse"]]]),
        metrics_mae=np.array([[m0["mae"], m1["mae"]]]),
        metrics_relative_rmse=np.array([[m0["relative_rmse"], m1["relative_rmse"]]]),
        metrics_correlation=np.array([[m0["correlation"], m1["correlation"]]]),
        metrics_angle=np.array([[m0["angle"], m1["angle"]]]),
        metrics_reference_rms=np.array([[m0["reference_rms"], m1["reference_rms"]]]),
        metrics_valid_fraction=np.array([[m0["valid_fraction"], m1["valid_fraction"]]]),
    )

    # ENVI BIP/HWC input and its known CHW representation.
    envi_input = np.arange(24, dtype=np.float32).reshape(2, 3, 4) / 10.0
    a.update(
        envi_input=envi_input,
        envi_expected=envi_input.transpose(2, 0, 1).copy(),
        envi_wavelengths=np.array([450.0, 550.0, 650.0, 750.0]),
    )
    return a


def _manifest() -> dict:
    specs = [
        (
            "calibration",
            "Dark/white reflectance calibration",
            1e-6,
            ["input", "dark", "white", "expected"],
        ),
        (
            "binning",
            "Exact 2x2 binning and missing-value block",
            1e-6,
            ["input", "expected", "invalid_input", "invalid_expected"],
        ),
        (
            "smooth",
            "Quadratic Savitzky-Golay smoothing and derivative",
            2e-5,
            ["input", "wavelengths", "expected", "derivative_expected"],
        ),
        (
            "snv",
            "SNV of proportional spectra and a flat spectrum",
            2e-5,
            ["input", "expected", "flat_input", "flat_expected"],
        ),
        (
            "msc",
            "Multiplicative scatter correction against a known reference",
            2e-5,
            ["input", "reference", "expected"],
        ),
        ("absorbance", "Floor-limited −log10 reflectance", 1e-6, ["input", "expected"]),
        (
            "metrics",
            "Analytic RMSE, MAE, correlation, SAM and relative error",
            2e-5,
            [
                "reference",
                "processed",
                "rmse",
                "mae",
                "relative_rmse",
                "correlation",
                "angle",
                "reference_rms",
                "valid_fraction",
            ],
        ),
        (
            "envi",
            "ENVI BIP/HWC input and expected CHW cube",
            1e-6,
            ["input", "expected", "wavelengths"],
        ),
    ]
    datasets = []
    for name, description, tolerance, keys in specs:
        datasets.append(
            {
                "name": name,
                "description": description,
                "tolerance": tolerance,
                "arrays": {key: f"{name}_{key}" for key in keys},
            }
        )
    return {
        "format_version": 1,
        "description": (
            "Deterministic analytic reference data; expected values are equation-derived."
        ),
        "datasets": datasets,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    arrays = _arrays()
    np.savez_compressed(OUT / "datasets.npz", **arrays)  # ty: ignore[invalid-argument-type]
    (OUT / "manifest.json").write_text(json.dumps(_manifest(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {len(arrays)} arrays and {len(_manifest()['datasets'])} datasets to {OUT}")


if __name__ == "__main__":
    main()
