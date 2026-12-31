# Algorithm domains and scientific contracts

This document is the human-readable counterpart of `spektrify.algorithms.algorithm_catalog()` and
`spektrify.preprocess.step_schema()`. The registries, rather than this prose alone, are tested for
coverage.

## Domain definitions

- **spatial**: the algorithm uses or changes the x/y dimensions, independently for each band.
- **spectral**: the algorithm uses or changes the band/wavelength dimension, independently for
  each pixel or spectrum.
- **both**: the algorithm genuinely combines spatial and spectral operations (for example,
  spatial sampling followed by a spectral transform).

A pointwise operation is classified by the axis of its values or statistics, not by the shape of
its output. Thus PCA is spectral even though it returns spatial score maps, and binning is
spatial even though it retains the band axis. Third-party steps default conservatively to
`both`; pass `domain=` to `register_step` when a more precise classification is known.

## Preprocessing steps and invalid values

Every built-in step has a keyword-only `invalid` parameter. It is included in the schema and in
exported provenance, including when it has the default value.

| Policy | Exact common behavior |
| --- | --- |
| `invalid="nan"` (default) | NaN and both infinities are treated as missing; infinities are canonicalized to NaN before the step. Each step then applies the missing-value rule below. |
| `invalid="zero"` | Every non-finite cube value is replaced by numeric zero before the step. This is an explicit data substitution, not an implicit NaN-aware reduction. |
| `invalid="raise"` | Raise `ValueError` if the input cube contains any NaN or infinity. Reference-specific strict checks are documented below. |

| Step | Domain | Step-specific missing-value behavior |
| --- | --- | --- |
| `clip` | spatial | Percentiles ignore NaN; the common policy is applied before clipping. |
| `calibrate` | spectral | Non-positive/near-zero white−dark spans, invalid references and saturated samples become NaN; invalid references are never replaced with plausible finite values. |
| `crop` | spatial | Slicing preserves invalid values after the common policy. |
| `bands` | spectral | Band selection preserves invalid values after the common policy. |
| `bin` | spatial | Block means ignore NaN; an all-missing block remains NaN. |
| `badpixels` | spatial | NaN/Inf are repaired from the local median when `fix_nan=True`; otherwise they remain NaN. |
| `flatfield` | both | The estimated surface uses finite pixels and assumes smooth illumination shared across bands; non-positive/non-finite gains become NaN, while low positive gains are floored to limit amplification. External cubes may supply per-band gains. |
| `whitebalance` | both | Patch/reference means ignore NaN; zero, negative, near-zero (at most 1e-12), or non-finite reference bands become NaN rather than receiving a fallback gain; invalid cube values propagate. |
| `destripe` | spatial | Line profiles use NaN-aware medians; missing profile/trend estimates are set to zero internally. |
| `align` | spatial | Invalid pixels are filled for correlation only; shifted out-of-footprint edges become NaN. |
| `smooth` | spectral | The matrix product propagates missing values; zero/raise policies are explicit alternatives. Wavelengths must be finite, strictly monotonic and uniformly spaced; nonuniform sampling is rejected rather than treated as uniform. |
| `snv` | spectral | Mean and standard deviation ignore NaN; missing samples remain NaN; flat/insufficient spectra become NaN. |
| `msc` | spectral | Missing pixel/reference bands are omitted from each fit; `min_valid_bands` controls the minimum (default 2). A globally flat/insufficient reference is rejected. Zero policy applies only to cube values, never to replace a missing reference; raise rejects non-finite references. |
| `absorbance` | spectral | The floor applies to finite values; NaN remains NaN, while zero policy maps missing input to floored finite absorbance. |

The same notes are available programmatically as each schema entry's `invalid_handling` field.
Custom steps should declare their own `invalid` field and policy, or document why they do not
accept one.

## Compute, image, capture, I/O and metrics catalog

### Analyzer products and statistics

| Algorithm | Domain |
| --- | --- |
| `compute.band_stats` | spatial |
| `compute.global_range` | both |
| `compute.mean_spectrum` | both |
| `compute.quality` | both |
| `compute.correlation` | spectral |
| `compute.stripe_profiles` | spatial |
| `compute.pca` | spectral |
| `compute.project` | spectral |
| `compute.rx` | spectral |
| `compute.pca_residual` | spectral |
| `compute.spectral_angle` | spectral |
| `compute.spectral_gradient` | spectral |
| `compute.summary_map` | spectral |
| `compute.region_stats` | spatial |
| `compute.line_profile` | both |
| `compute.scatter_points` | both |
| `compute.volume` | both |
| `compute.thumbnails` | both |
| `compute.clusters` | spectral |
| `compute.band_math` | both |
| `compute.bandmath.safe_eval` | both |
| `compute.regions.region_mask` | spatial |

### Image operations exposed to band math

| Algorithm | Domain |
| --- | --- |
| `compute.imageops.stretch`, `quantize`, `equalize`, `otsu`, `subsample` | spatial |
| `compute.imageops.box`, `gauss`, `median`, `dx`, `dy`, `grad`, `laplace` | spatial |
| `compute.imageops.fft`, `lowpass`, `highpass` | spatial |
| `compute.imageops.erode`, `dilate`, `opening`, `closing` | spatial |
| `compute.imageops.components`, `area`, `harris` | spatial |
| `compute.imageops.kmeans`, `nearest` | spectral (feature vectors such as pixel spectra) |

### Capture simulations and snapshot-mosaic interchange

| Algorithm | Domain |
| --- | --- |
| `compute.capture.expose`, `defocus`, `bayer`, `debayer`, `demosaic`, `scan` | spatial |
| `compute.capture.mosaic_frame` | both |
| `io.demosaic.block`, `io.demosaic.bilinear`, `io.demosaic.mosaic` | both |

### Spectral preservation metrics

| Algorithm | Domain |
| --- | --- |
| `metrics.spectral_rmse`, `metrics.spectral_mae` | spectral |
| `metrics.spectral_correlation`, `metrics.spectral_angle` | spectral |
| `metrics.spectral_preservation`, `metrics.spectral_preservation_metrics` | spectral |
| `metrics.cube_spectral_preservation` | spectral |
| `metrics.invalid_fraction` | both |
| `metrics.registration_error` | spatial |
| `metrics.detection_scores` | both |
| `metrics.stripe_energy` | spatial |

## Spectral preservation and validation metrics

`spektrify.metrics` accepts a spectral axis explicitly (`axis=0` for `(C, H, W)`, or
`axis=-1` for `(N, C)`). Its default `invalid="nan"` mode uses pairwise-finite samples; `omit`
is an alias. `zero` substitutes zero before calculation, and `raise` rejects invalid samples.
The report's `valid_fraction` always describes the original inputs.

- RMSE and MAE are calculated over valid spectral samples and retain input units.
- `relative_rmse = RMSE / sqrt(mean(reference²))`; it is NaN for a zero reference RMS.
- `correlation` is Pearson's r and is NaN for fewer than two samples or a constant spectrum.
- `spectral_angle` is `arccos(dot/(||reference|| ||processed||))` in radians (degrees optional);
  zero-norm spectra are undefined.
- `spectral_preservation()` returns RMSE, MAE, relative RMSE, correlation, angle, reference RMS
  and valid fraction. Undefined values are NaN, never a misleading perfect score.
- `invalid_fraction()` reports NaN/Inf frequency; `registration_error()` is RMS shift error in
  pixels over finite estimates; `detection_scores()` returns precision/recall/F1 with NaN for
  undefined ratios; `stripe_energy()` is the mean squared second difference of a spatial line
  profile. Stripe energy is a screening statistic: straight scene edges can also produce it.

### PCA, SAM and RX assumptions

PCA uses deterministic complete-case samples (pixels with every band finite), records
`n_samples` and `missing_policy`, and never imputes missing values. This avoids fabricated
spectra but can introduce sampling bias when missingness is not random. Insufficient or
zero-variance fits return NaN arrays with `valid=False`; they do not return identity components
or unit eigenvalues. Analyzer SAM uses pairwise-finite bands and validates reference length,
finite values and optional wavelength compatibility; zero-norm spectra are NaN.

RX is explicitly **global PCA-reduced Reed–Xiaoli**, not full-dimensional RX when `k < C`.
It limits components by sample rank and applies a relative eigenvalue floor
(`regularization`, default `1e-12`) for singular covariance. It does not model a local background.
See [SCIENTIFIC_VALIDATION.md](SCIENTIFIC_VALIDATION.md) for independent numerical checks and
known limitations.

## Reference data, ground truth and benchmark

The equation-derived datasets live in [`src/spektrify/reference_data`](../src/spektrify/reference_data/README.md).
They cover calibration, binning, Savitzky–Golay smoothing/derivatives, SNV, MSC, absorbance,
metrics and ENVI layout. `tests/test_ground_truth.py` asserts numerical expected outputs, not
just execution. Regenerate them independently with:

```bash
python scripts/generate_reference_data.py
```

Run the reproducible benchmark with:

```bash
python scripts/benchmark.py --no-external       # analytic + spektrify ENVI checks only
python scripts/benchmark.py --output report.json # includes optional external tracks
```

Install Spectral Python in the active environment to enable its spectral-angle and ENVI
cross-reader tracks (`uv pip install spectral`, or `python -m pip install spectral`). Missing
optional dependencies produce `skipped` statuses; numerical or
API mismatches produce `failed` statuses and a non-zero CLI exit. ENVI is an interchange format,
so that track checks data/layout agreement rather than pretending ENVI is a preprocessing
algorithm.

## Exported preprocessing provenance

A processed `Cube` contains:

- `meta["preprocessing"]`: the backward-compatible human-readable chain;
- `meta["preprocessing_steps"]`: an ordered list of records with `name`, effective `params`,
  `domain`, and `invalid_handling`.

`save_cube()` writes these records in the versioned `spektrify_metadata` JSON dataset of both
NPZ and HDF5 files. NumPy array parameters are losslessly tagged with dtype, shape and C-order
bytes (base64 in JSON), preserving NaN/Inf and allowing `Pipeline.from_json()` to reconstruct
the step. Raw label maps and other large in-memory arrays remain excluded from `json_meta()`.
