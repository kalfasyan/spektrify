"""Deterministic synthetic cubes with known clean data and optional sensor artifacts."""

from __future__ import annotations

import numpy as np

from spektrify.model import Cube


def make_cube(
    *,
    height: int = 24,
    width: int = 28,
    bands: int = 8,
    seed: int = 0,
    noise: float = 0.0,
    dead_pixels: bool = False,
    missing_bands: bool = False,
    saturation: bool = False,
    stripes: bool = False,
    illumination: bool = False,
    shifts: bool = False,
    wavelength_dependent: bool = False,
) -> tuple[Cube, np.ndarray]:
    """Return ``(cube_with_optional_artifacts, clean_cube_data)``.

    The clean scene contains two spectral materials and smooth spatial abundances.  Artifact
    switches are deterministic for a given seed and make the expected registration, invalid-data,
    stripe and anomaly tests reproducible.  This helper is test-only; production demos remain in
    :mod:`spektrify.io.synthetic`.
    """
    if min(height, width) < 6 or bands < 4:
        raise ValueError("synthetic validation cubes need at least 6×6 pixels and 4 bands")
    if noise < 0 or not np.isfinite(noise):
        raise ValueError("noise must be finite and non-negative")
    rng = np.random.default_rng(seed)
    wavelengths = np.linspace(400.0, 700.0, bands)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    abundance = 0.85 + 0.15 * np.sin(xx / 5.0) * np.cos(yy / 7.0)
    background = 0.2 + 0.1 * (wavelengths - 400.0) / 300.0
    leaf = (
        0.1
        + 0.3 / (1.0 + np.exp(-(wavelengths - 550.0) / 30.0))
        - 0.08 * np.exp(-(((wavelengths - 675.0) / 25.0) ** 2))
    )
    target = 0.4 + 0.2 * np.exp(-(((wavelengths - 650.0) / 40.0) ** 2))
    clean = background[:, None, None] * abundance[None]
    leaf_mask = (xx - width / 3) ** 2 + (yy - height / 3) ** 2 < (min(height, width) / 5) ** 2
    clean = np.where(leaf_mask[None], leaf[:, None, None] * abundance[None], clean)
    target_mask = (xx > 2 * width / 3) & (yy > 2 * height / 3)
    clean = np.where(target_mask[None], target[:, None, None], clean)
    clean = np.asarray(clean, dtype=np.float32)
    data = clean.copy()

    if illumination:
        vignette = 1.0 - 0.3 * (((xx - width / 2) / width) ** 2 + ((yy - height / 2) / height) ** 2)
        data *= vignette[None]
    if wavelength_dependent:
        response = 1.0 + 0.1 * np.sin(np.linspace(0.0, 2.0 * np.pi, bands))
        data *= response[:, None, None]
    if stripes:
        data += (0.08 * np.sin(np.arange(width) * 1.3))[None, None, :]
    if shifts:
        for band in range(bands):
            data[band] = np.roll(data[band], (band % 3) - 1, axis=1)
    if noise:
        data += rng.normal(0.0, noise, data.shape)
    if dead_pixels:
        data[0, 2, 3] = 0.0
        data[1, 3, 4] = np.nan
    if missing_bands:
        data[-1, :2, :2] = np.nan
    if saturation:
        data[:, :2, :2] = 2.0
    cube = Cube(
        data.astype(np.float32),
        wavelengths,
        meta={"labels": leaf_mask.astype(np.uint8), "label_names": ["background", "leaf"]},
    )
    return cube, clean
