"""Built-in preprocessing steps. Each is a few lines of NumPy on the ``(C, H, W)`` cube."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from spektrify._numeric import nanmean
from spektrify.model import Cube
from spektrify.preprocess import references as refs
from spektrify.preprocess.base import InvalidStep, param, register_step


@register_step(
    "clip",
    "Cap each band at a high percentile (suppresses specular highlights).",
    domain="spatial",
    invalid_handling=(
        "Percentiles ignore NaN. invalid='nan' canonicalizes non-finite inputs to NaN, "
        "'zero' replaces them before clipping, and 'raise' rejects them."
    ),
)
@dataclass(frozen=True)
class Clip(InvalidStep):
    percentile: float = param(99.98, "Per-band upper percentile, in (0, 100].")
    clip_negatives: bool = param(True, "Set values below zero (dark-level noise) to 0.")

    def __call__(self, cube: Cube) -> Cube:
        if not 0 < self.percentile <= 100:
            raise ValueError(f"percentile must be in (0, 100], got {self.percentile}")
        data = cube.data.copy()
        if self.clip_negatives:
            np.maximum(data, 0, out=data, where=np.isfinite(data))
        caps = np.nanpercentile(data.reshape(cube.n_bands, -1), self.percentile, axis=1)
        np.minimum(data, caps[:, None, None], out=data, where=np.isfinite(data))
        return cube.with_data(data)


@register_step(
    "calibrate",
    "Reflectance from dark and white references: (x − dark) / (white − dark), "
    "scaled for exposure time.",
    domain="spectral",
    invalid_handling=(
        "Non-positive or near-zero white−dark spans, invalid references and saturated samples "
        "become NaN. The common invalid policy applies to cube values; invalid references are "
        "never replaced with plausible finite values."
    ),
)
@dataclass(frozen=True)
class Calibrate(InvalidStep):
    dark: str | np.ndarray = param(
        "0", "A number, or a file with a spectrum (C,) or a cube of the same size.", path=True
    )
    white: str | np.ndarray = param(
        "", "Same as dark. Empty = only subtract the dark level.", path=True
    )
    clamp: bool = param(False, "Set negative reflectance (noise below the dark level) to 0.")
    eps: float = param(1e-6, "Where white − dark is smaller than this, the result is NaN.")
    exposure: float = param(
        0.0, "Exposure time of the image. Set both times if they differ (same unit)."
    )
    white_exposure: float = param(0.0, "Exposure time of the white reference.")
    saturation: float = param(
        0.0, "Raw values at or above this are clipped and become NaN (0 = don't check)."
    )

    def __call__(self, cube: Cube) -> Cube:
        if not np.isfinite(self.eps) or self.eps <= 0:
            raise ValueError("eps must be a finite positive number")
        if not np.isfinite(self.saturation) or self.saturation < 0:
            raise ValueError("saturation must be finite and ≥ 0 (0 disables the check)")
        scale = self._exposure_scale()
        dark = refs.per_band(self.dark, cube, what="dark reference")
        if self.invalid == "raise" and not np.isfinite(dark).all():
            raise ValueError("dark reference contains NaN or Inf")
        # Invalid references are missing measurements, not zero-valued calibration targets.
        dark = np.where(np.isfinite(dark), dark, np.nan)
        data = cube.data - dark
        if self.saturation > 0:
            data = np.where(cube.data >= self.saturation, np.nan, data)
        if refs.is_set(self.white):
            white = refs.per_band(self.white, cube, what="white reference")
            if self.invalid == "raise" and not np.isfinite(white).all():
                raise ValueError("white reference contains NaN or Inf")
            white = np.where(np.isfinite(white), white, np.nan)
            raw_span = white - dark
            # Reflectance requires a strictly positive, numerically usable span.  In particular,
            # W < D must not turn into a negative or otherwise plausible reflectance.
            span = np.where(np.isfinite(raw_span) & (raw_span > self.eps), raw_span, np.nan)
            if self.saturation > 0:
                span = np.where(white >= self.saturation, np.nan, span)
            data = data / span * scale
        if self.clamp:
            np.maximum(data, 0, out=data, where=np.isfinite(data))
        return cube.with_data(data)

    def _exposure_scale(self) -> np.float32:
        """A longer white exposure makes the sample look too dark by the same factor."""
        times = (self.exposure, self.white_exposure)
        if not all(np.isfinite(t) for t in times):
            raise ValueError("exposure times must be finite")
        if times == (0, 0):
            return np.float32(1)
        if min(times) <= 0:
            raise ValueError("set both exposure and white_exposure, as positive times")
        if not refs.is_set(self.white):
            raise ValueError("exposure times need a white reference")
        return np.float32(self.white_exposure / self.exposure)


@register_step(
    "crop",
    "Keep a rectangle of the image (0 for x1 / y1 means up to the edge).",
    domain="spatial",
    invalid_handling="Slicing preserves invalid values after the common invalid policy is applied.",
)
@dataclass(frozen=True)
class Crop(InvalidStep):
    x0: int = param(0, "Left column (inclusive).")
    y0: int = param(0, "Top row (inclusive).")
    x1: int = param(0, "Right column (exclusive).")
    y1: int = param(0, "Bottom row (exclusive).")

    def __call__(self, cube: Cube) -> Cube:
        data = cube.data[:, self.y0 : self.y1 or None, self.x0 : self.x1 or None]
        if data.size == 0:
            raise ValueError("crop leaves an empty image")
        return cube.with_data(data)


@register_step(
    "bands",
    "Keep a range of bands, e.g. to drop noisy ones at the edges.",
    domain="spectral",
    invalid_handling="Band selection preserves invalid values after the common policy is applied.",
)
@dataclass(frozen=True)
class Bands(InvalidStep):
    start: int = param(0, "First band to keep.")
    stop: int = param(0, "Band to stop before (0 = through the last band).")

    def __call__(self, cube: Cube) -> Cube:
        sel = slice(self.start, self.stop or None)
        if cube.data[sel].shape[0] == 0:
            raise ValueError("band range is empty")
        wl = None if cube.wavelengths is None else cube.wavelengths[sel]
        return cube.with_data(cube.data[sel], wavelengths=wl)


@register_step(
    "bin",
    "Average f × f pixel blocks: less noise, smaller cube.",
    domain="spatial",
    invalid_handling="Block means ignore NaN; an all-missing block remains NaN.",
)
@dataclass(frozen=True)
class Bin(InvalidStep):
    factor: int = param(2, "Block size in pixels.")

    def __call__(self, cube: Cube) -> Cube:
        f = self.factor
        if f < 1:
            raise ValueError("bin factor must be ≥ 1")
        c, h, w = cube.data.shape
        hh, ww = h // f, w // f
        if not hh or not ww:
            raise ValueError("bin factor is larger than the image")
        blocks = cube.data[:, : hh * f, : ww * f].reshape(c, hh, f, ww, f)
        return cube.with_data(nanmean(blocks, axis=(2, 4)))  # all-NaN blocks stay NaN
