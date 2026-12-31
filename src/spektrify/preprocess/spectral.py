"""Spectral-axis preprocessing: smoothing / derivatives, SNV, MSC, absorbance."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from spektrify._numeric import nanmean
from spektrify.model import Cube
from spektrify.preprocess import _ops as ops
from spektrify.preprocess import references as refs
from spektrify.preprocess.base import InvalidStep, param, register_step


@register_step(
    "smooth",
    "Savitzky-Golay smoothing along the spectrum, optionally a derivative.",
    domain="spectral",
    invalid_handling=(
        "The filter is a matrix product: a missing value propagates through every output that "
        "uses it; invalid='zero' substitutes zero and 'raise' rejects the cube. Wavelength axes "
        "must be finite, strictly monotonic and uniformly spaced; nonuniform sampling is rejected."
    ),
)
@dataclass(frozen=True)
class Smooth(InvalidStep):
    window: int = param(7, "Window length in bands (odd, ≥ 3).")
    order: int = param(2, "Polynomial order (smaller than the window).")
    deriv: int = param(0, "0 = smoothed spectrum, 1 or 2 = derivative (per wavelength unit).")

    def __call__(self, cube: Cube) -> Cube:
        delta = 1.0
        if cube.wavelengths is not None:
            wavelengths = np.asarray(cube.wavelengths, dtype=np.float64)
            if wavelengths.ndim != 1 or wavelengths.size != cube.n_bands:
                raise ValueError("wavelength axis must have one value per band")
            if not np.isfinite(wavelengths).all():
                raise ValueError("wavelengths must be finite")
            if cube.n_bands > 1:
                intervals = np.diff(wavelengths)
                if not (np.all(intervals > 0) or np.all(intervals < 0)):
                    raise ValueError("wavelengths must be strictly monotonic")
                if not np.allclose(intervals, intervals[0], rtol=1e-6, atol=1e-12):
                    raise ValueError(
                        "nonuniform wavelength sampling is not supported by this Savitzky-Golay "
                        "implementation; resample to a uniform axis first"
                    )
                delta = float(intervals[0])
        m = ops.savgol_matrix(cube.n_bands, self.window, self.order, self.deriv, delta)
        flat = cube.data.reshape(cube.n_bands, -1)
        return cube.with_data((m @ flat).reshape(cube.data.shape))


@register_step(
    "snv",
    "Standard normal variate: normalise each pixel spectrum (scatter, brightness).",
    domain="spectral",
    invalid_handling=(
        "Mean and standard deviation ignore NaN; missing samples remain NaN, and a spectrum "
        "with insufficient/flat valid data becomes NaN."
    ),
)
@dataclass(frozen=True)
class SNV(InvalidStep):
    def __call__(self, cube: Cube) -> Cube:
        return cube.with_data(ops.snv(cube.data))


@register_step(
    "msc",
    "Multiplicative scatter correction against a reference spectrum.",
    domain="spectral",
    invalid_handling=(
        "Bands with missing pixel/reference values are omitted from each fit; a globally flat "
        "reference is rejected. invalid='zero' applies only to cube values, never to replace a "
        "missing reference; invalid='raise' rejects non-finite references as well as cube values."
    ),
)
@dataclass(frozen=True)
class MSC(InvalidStep):
    reference: str | np.ndarray = param(
        "", "Reference spectrum file. Empty = the mean spectrum of the cube.", path=True
    )
    min_valid_bands: int = param(
        2, "Minimum finite pixel/reference bands required for each regression fit (≥ 2)."
    )

    def __call__(self, cube: Cube) -> Cube:
        if (
            not isinstance(self.min_valid_bands, (int, np.integer))
            or not 2 <= self.min_valid_bands <= cube.n_bands
        ):
            raise ValueError("min_valid_bands must be an integer between 2 and the band count")
        if refs.is_set(self.reference):
            ref = refs.spectrum(self.reference, cube, what="reference spectrum")
        else:
            ref = nanmean(cube.data.reshape(cube.n_bands, -1), axis=1)
        if self.invalid == "raise" and not np.isfinite(ref).all():
            raise ValueError("reference spectrum contains NaN or Inf")
        return cube.with_data(ops.msc(cube.data, ref, min_valid_bands=self.min_valid_bands))


@register_step(
    "absorbance",
    "Convert reflectance to absorbance: −log10(R).",
    domain="spectral",
    invalid_handling=(
        "The floor is applied only to finite values; NaN remains NaN, while invalid='zero' "
        "maps missing input to the floored finite absorbance."
    ),
)
@dataclass(frozen=True)
class Absorbance(InvalidStep):
    floor: float = param(1e-4, "Reflectance below this is raised to it (avoids log of ≤ 0).")

    def __call__(self, cube: Cube) -> Cube:
        if self.floor <= 0:
            raise ValueError("floor must be positive")
        with np.errstate(invalid="ignore"):
            data = -np.log10(np.maximum(cube.data, self.floor))
        return cube.with_data(data)
