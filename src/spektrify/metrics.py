"""Quantitative spectral-preservation metrics.

The functions accept any NumPy-compatible arrays with a spectral axis (``axis=0`` for the
repository's ``(C, H, W)`` cubes, or ``axis=-1`` for ``(N, C)`` spectra).  By default,
``invalid='nan'`` uses only pairwise-finite samples: a sample is omitted when either input is
NaN or infinite.  ``invalid='raise'`` rejects any such sample, and ``invalid='zero'`` explicitly
substitutes zero before calculating metrics.  ``valid_fraction`` always describes the original
inputs, including when zero substitution is requested.

RMSE/MAE and relative RMSE have the same units as the input.  Correlation is Pearson's r over
the spectral axis, spectral angle is the sampler angle in radians, and all undefined results
(for example a constant spectrum or an all-invalid slice) are NaN rather than a misleading 0.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from spektrify._numeric import nanmedian

Metric = float | NDArray[np.float64]
INVALID_METRIC_POLICIES = ("nan", "omit", "zero", "raise")


def _prepare(
    reference: ArrayLike, processed: ArrayLike, invalid: str
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_], NDArray[np.bool_]]:
    if invalid == "omit":
        invalid = "nan"
    if invalid not in INVALID_METRIC_POLICIES:
        raise ValueError(f"invalid must be one of {', '.join(INVALID_METRIC_POLICIES)}")
    ref = np.asarray(reference, dtype=np.float64)
    proc = np.asarray(processed, dtype=np.float64)
    if ref.shape != proc.shape:
        raise ValueError(f"reference and processed shapes differ: {ref.shape} != {proc.shape}")
    if ref.ndim == 0:
        raise ValueError("spectral metrics need at least one spectral axis")
    original_valid = np.isfinite(ref) & np.isfinite(proc)
    if invalid == "raise":
        if not original_valid.all():
            raise ValueError("reference/processed arrays contain NaN or Inf")
        compute_valid = original_valid
    elif invalid == "zero":
        ref = np.where(np.isfinite(ref), ref, 0.0)
        proc = np.where(np.isfinite(proc), proc, 0.0)
        compute_valid = np.ones(ref.shape, dtype=bool)
    else:
        # Masked values are replaced internally as well, preventing Inf−Inf or other invalid
        # arithmetic from leaking warnings/NaNs into a pairwise-finite calculation.
        ref = np.where(np.isfinite(ref), ref, 0.0)
        proc = np.where(np.isfinite(proc), proc, 0.0)
        compute_valid = original_valid
    return ref, proc, compute_valid, original_valid


def _spectral_view(
    ref: NDArray[np.float64], proc: NDArray[np.float64], mask: NDArray[np.bool_], axis: int
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]:
    if not isinstance(axis, (int, np.integer)):
        raise TypeError("axis must be an integer")
    axis = int(axis)
    if axis < 0:
        axis += ref.ndim
    if not 0 <= axis < ref.ndim:
        raise ValueError(f"axis {axis} is outside an array with {ref.ndim} dimensions")
    return (
        np.moveaxis(ref, axis, 0),
        np.moveaxis(proc, axis, 0),
        np.moveaxis(mask, axis, 0),
    )


def _finish(value: Metric) -> Metric:
    value = np.asarray(value, dtype=np.float64)
    return float(value) if value.ndim == 0 else value


def _count_and_sums(
    ref: NDArray[np.float64], proc: NDArray[np.float64], mask: NDArray[np.bool_]
) -> tuple[NDArray[np.int64], NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    count = mask.sum(axis=0)
    safe_count = np.where(count > 0, count, 1)
    ref_sum = np.where(mask, ref, 0.0).sum(axis=0)
    proc_sum = np.where(mask, proc, 0.0).sum(axis=0)
    return count, ref_sum / safe_count, proc_sum / safe_count, safe_count


def _rmse_mae(
    ref: NDArray[np.float64], proc: NDArray[np.float64], mask: NDArray[np.bool_]
) -> tuple[Metric, Metric, NDArray[np.float64], NDArray[np.int64]]:
    count = mask.sum(axis=0)
    safe_count = np.where(count > 0, count, 1)
    difference = np.where(mask, ref - proc, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mae = np.where(count > 0, np.abs(difference).sum(axis=0) / safe_count, np.nan)
        rmse = np.sqrt(np.where(count > 0, (difference**2).sum(axis=0) / safe_count, np.nan))
    return _finish(rmse), _finish(mae), rmse, count


def _correlation(
    ref: NDArray[np.float64], proc: NDArray[np.float64], mask: NDArray[np.bool_]
) -> NDArray[np.float64]:
    count, ref_mean, proc_mean, _ = _count_and_sums(ref, proc, mask)
    ref_centered = np.where(mask, ref - ref_mean, 0.0)
    proc_centered = np.where(mask, proc - proc_mean, 0.0)
    covariance = (ref_centered * proc_centered).sum(axis=0)
    ref_variance = (ref_centered**2).sum(axis=0)
    proc_variance = (proc_centered**2).sum(axis=0)
    denominator = np.sqrt(ref_variance * proc_variance)
    out = np.full(count.shape, np.nan, dtype=np.float64)
    valid = (count >= 2) & (denominator > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        np.divide(covariance, denominator, out=out, where=valid)
    return np.clip(out, -1.0, 1.0)


def _angle(
    ref: NDArray[np.float64], proc: NDArray[np.float64], mask: NDArray[np.bool_]
) -> NDArray[np.float64]:
    count = mask.sum(axis=0)
    dot = np.where(mask, ref * proc, 0.0).sum(axis=0)
    ref_norm = np.sqrt(np.where(mask, ref * ref, 0.0).sum(axis=0))
    proc_norm = np.sqrt(np.where(mask, proc * proc, 0.0).sum(axis=0))
    denominator = ref_norm * proc_norm
    valid = (count > 0) & (denominator > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        cosine = np.divide(dot, denominator, out=np.full(count.shape, np.nan), where=valid)
        cosine = np.where(np.isclose(cosine, 1.0, rtol=0.0, atol=1e-12), 1.0, cosine)
        cosine = np.where(np.isclose(cosine, -1.0, rtol=0.0, atol=1e-12), -1.0, cosine)
        angles = np.arccos(np.clip(cosine, -1.0, 1.0))
    return np.where(valid, angles, np.nan).astype(np.float64)


def _relative_rmse(
    ref: NDArray[np.float64], rmse: NDArray[np.float64], mask: NDArray[np.bool_]
) -> NDArray[np.float64]:
    count = mask.sum(axis=0)
    safe_count = np.where(count > 0, count, 1)
    reference_rms = np.sqrt(np.where(mask, ref * ref, 0.0).sum(axis=0) / safe_count)
    out = np.full(count.shape, np.nan, dtype=np.float64)
    valid = (count > 0) & (reference_rms > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        np.divide(rmse, reference_rms, out=out, where=valid)
    return out


def spectral_rmse(
    reference: ArrayLike, processed: ArrayLike, *, axis: int = 0, invalid: str = "nan"
) -> Metric:
    """Root-mean-square error along the spectral axis, using pairwise-finite samples."""
    ref, proc, mask, _ = _prepare(reference, processed, invalid)
    ref, proc, mask = _spectral_view(ref, proc, mask, axis)
    rmse, _, _, _ = _rmse_mae(ref, proc, mask)
    return rmse


def spectral_mae(
    reference: ArrayLike, processed: ArrayLike, *, axis: int = 0, invalid: str = "nan"
) -> Metric:
    """Mean absolute error along the spectral axis, using pairwise-finite samples."""
    ref, proc, mask, _ = _prepare(reference, processed, invalid)
    ref, proc, mask = _spectral_view(ref, proc, mask, axis)
    _, mae, _, _ = _rmse_mae(ref, proc, mask)
    return mae


def spectral_correlation(
    reference: ArrayLike, processed: ArrayLike, *, axis: int = 0, invalid: str = "nan"
) -> Metric:
    """Pearson correlation between two spectra; NaN for fewer than two or flat spectra."""
    ref, proc, mask, _ = _prepare(reference, processed, invalid)
    ref, proc, mask = _spectral_view(ref, proc, mask, axis)
    return _finish(_correlation(ref, proc, mask))


def spectral_angle(
    reference: ArrayLike,
    processed: ArrayLike,
    *,
    axis: int = 0,
    invalid: str = "nan",
    degrees: bool = False,
) -> Metric:
    """Spectral angle (SAM) in radians, or degrees when ``degrees=True``."""
    ref, proc, mask, _ = _prepare(reference, processed, invalid)
    ref, proc, mask = _spectral_view(ref, proc, mask, axis)
    result = _angle(ref, proc, mask)
    if degrees:
        result = np.degrees(result)
    return _finish(result)


def spectral_preservation(
    reference: ArrayLike, processed: ArrayLike, *, axis: int = 0, invalid: str = "nan"
) -> dict[str, Metric]:
    """Return a consistent set of spectral-preservation metrics.

    The report contains ``rmse``, ``mae``, ``relative_rmse``, ``correlation``,
    ``spectral_angle``, ``reference_rms`` and ``valid_fraction``.  Each value is a scalar for
    a one-dimensional input or an array with the non-spectral dimensions for a cube/sample
    collection.  No invalid pair is silently counted as a perfect match.
    """
    ref, proc, mask, original_mask = _prepare(reference, processed, invalid)
    ref, proc, mask = _spectral_view(ref, proc, mask, axis)
    original_mask = np.moveaxis(original_mask, axis if axis >= 0 else axis + ref.ndim, 0)
    _, mae, rmse, count = _rmse_mae(ref, proc, mask)
    correlation = _correlation(ref, proc, mask)
    angle = _angle(ref, proc, mask)
    relative = _relative_rmse(ref, rmse, mask)
    safe_count = np.where(count > 0, count, 1)
    reference_rms = np.sqrt(np.where(mask, ref * ref, 0.0).sum(axis=0) / safe_count)
    valid_fraction = original_mask.mean(axis=0)
    return {
        "rmse": _finish(rmse),
        "mae": _finish(mae),
        "relative_rmse": _finish(relative),
        "correlation": _finish(correlation),
        "spectral_angle": _finish(angle),
        "reference_rms": _finish(reference_rms),
        "valid_fraction": _finish(valid_fraction),
    }


def spectral_preservation_metrics(
    reference: ArrayLike, processed: ArrayLike, *, axis: int = 0, invalid: str = "nan"
) -> dict[str, Metric]:
    """Alias with an explicit name for notebooks and reporting code."""
    return spectral_preservation(reference, processed, axis=axis, invalid=invalid)


def cube_spectral_preservation(
    reference: Any, processed: Any, *, invalid: str = "nan"
) -> dict[str, Metric]:
    """Compare two :class:`spektrify.model.Cube` objects along their band axis."""
    if reference.data.shape != processed.data.shape:
        raise ValueError("reference and processed cubes must have the same shape")
    return spectral_preservation(reference.data, processed.data, axis=0, invalid=invalid)


def invalid_fraction(data: ArrayLike, *, axis: int | tuple[int, ...] | None = None) -> Metric:
    """Fraction of NaN/Inf measurements, globally or along ``axis``."""
    array = np.asarray(data)
    result = np.asarray((~np.isfinite(array)).mean(axis=axis), dtype=np.float64)
    return _finish(result)


def registration_error(
    estimated: ArrayLike,
    expected: ArrayLike,
    *,
    axis: int | tuple[int, ...] | None = None,
) -> Metric:
    """RMS registration error in pixels over pairwise-finite shift estimates.

    With ``axis=None`` this is one scalar; with an axis it returns one error per remaining
    coordinate.  Invalid estimates are omitted and an empty valid set returns NaN.
    """
    est = np.asarray(estimated, dtype=np.float64)
    exp = np.asarray(expected, dtype=np.float64)
    if est.shape != exp.shape:
        raise ValueError(f"estimated and expected shapes differ: {est.shape} != {exp.shape}")
    valid = np.isfinite(est) & np.isfinite(exp)
    difference = np.where(valid, est - exp, 0.0)
    count = valid.sum(axis=axis)
    safe_count = np.where(count > 0, count, 1)
    result = np.full(count.shape, np.nan, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        np.sqrt(
            np.divide((difference**2).sum(axis=axis), safe_count, out=result, where=count > 0),
            out=result,
        )
    return _finish(result)


def detection_scores(y_true: ArrayLike, y_pred: ArrayLike) -> dict[str, float]:
    """Precision, recall and F1 for binary anomaly/artifact detection labels.

    Undefined ratios (for example recall when there are no positive truth labels) are NaN.
    Inputs must contain only finite binary 0/1 values.
    """
    true = np.asarray(y_true)
    pred = np.asarray(y_pred)
    if true.shape != pred.shape:
        raise ValueError("detection labels must have the same shape")
    if not np.isfinite(true).all() or not np.isfinite(pred).all():
        raise ValueError("detection labels must be finite")
    if not (np.all((true == 0) | (true == 1)) and np.all((pred == 0) | (pred == 1))):
        raise ValueError("detection labels must be binary 0/1 values")
    true_bool, pred_bool = true.astype(bool), pred.astype(bool)
    tp = int(np.count_nonzero(true_bool & pred_bool))
    fp = int(np.count_nonzero(~true_bool & pred_bool))
    fn = int(np.count_nonzero(true_bool & ~pred_bool))
    precision = tp / (tp + fp) if tp + fp else float("nan")
    recall = tp / (tp + fn) if tp + fn else float("nan")
    f1 = (
        2 * precision * recall / (precision + recall)
        if np.isfinite(precision) and np.isfinite(recall) and precision + recall > 0
        else float("nan")
    )
    return {"precision": precision, "recall": recall, "f1": f1}


def stripe_energy(image: ArrayLike, *, axis: int = 1) -> float:
    """Mean squared second difference of a spatial line profile, in input units squared.

    ``axis=1`` measures column profiles and ``axis=0`` row profiles.  The profile is a median
    across the other spatial dimension; NaN/Inf are omitted.  This is a screening statistic,
    not proof of a detector defect: straight scene edges can also produce a second difference.
    """
    array = np.asarray(image, dtype=np.float64)
    if array.ndim != 2:
        raise ValueError("stripe_energy expects one 2-D image")
    if axis not in (0, 1):
        raise ValueError("axis must be 0 (rows) or 1 (columns)")
    array = np.where(np.isfinite(array), array, np.nan)
    profile = nanmedian(array, axis=1 - axis)
    if profile.size < 3:
        return float("nan")
    residual = profile[1:-1] - 0.5 * (profile[:-2] + profile[2:])
    valid = np.isfinite(residual)
    return float(np.mean(residual[valid] ** 2)) if valid.any() else float("nan")


__all__ = [
    "INVALID_METRIC_POLICIES",
    "cube_spectral_preservation",
    "detection_scores",
    "invalid_fraction",
    "registration_error",
    "spectral_angle",
    "spectral_correlation",
    "spectral_mae",
    "spectral_preservation",
    "spectral_preservation_metrics",
    "spectral_rmse",
    "stripe_energy",
]
