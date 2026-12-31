# Scientific validation framework

## Purpose and evidence standard

This document describes what was tested, with which independent references, and what remains
unproven. A passing unit test establishes software behavior for the stated case; it does not by
itself establish scientific validity for every sensor, scene, or missing-data mechanism.

The reusable deterministic factory is `tests/scientific_validation/synthetic.py::make_cube`.
It returns a cube with optional artifacts and the corresponding clean `(C, H, W)` data. It supports
known spectral materials, spatial structure, additive noise, dead pixels, missing bands,
saturation, detector stripes, illumination gradients, integer shifts, and wavelength-dependent
response. Random seeds are fixed; artifact switches make each case reproducible.

## Analytical and synthetic cases

| Area | Cases and expected result | Independent/reference check |
| --- | --- | --- |
| Reflectance calibration | `I=D → 0`, `I=W → 1`; valid exposure normalization; `W<=D`, near-zero span, invalid reference, saturation and invalid parameters are NaN or explicit errors | Hand-calculated arrays in `test_calibration.py`; existing exposure tests |
| Binning | Exact 2×2 means; NaN/Inf omitted; all-missing blocks remain NaN | Equation-derived arrays in `reference_data` and `test_ground_truth.py` |
| Savitzky–Golay | Quadratic reproduction, first/second derivatives, edge behavior, invalid window/order | SciPy `scipy.signal.savgol_filter` when SciPy is installed; analytical polynomial truth otherwise |
| SNV | Proportional spectra have identical zero-mean/unit-population-std output; flat spectra are NaN | Hand-calculated spectra |
| MSC | Known `a+b·ref` pixels recover `ref`; finite-band fits, insufficient bands, flat references and zero slopes | Analytical construction in `test_msc.py` and `test_ground_truth.py` |
| Absorbance | `−log10(max(R,1e-4))`, including zero reflectance | Direct mathematical expected values |
| Flat-field | Known vignette illumination is removed up to the documented global gain normalization; invalid/non-positive gains and low positive gains are explicit | Synthetic vignette cases in `test_preprocess_methods.py`; invalid-gain cases in `test_flatfield.py` |
| White balance | Known per-band gains equalize a patch/reference; zero, negative, near-zero and non-finite reference bands become NaN | Exact gains and invalid-reference cases in `test_registered_steps.py`; existing patch/reference/gray-world tests |
| Clip, crop and bands | Exact percentile clipping, spatial slicing and band/wavelength selection | Hand-calculated arrays in `test_registered_steps.py` |
| SAM | Identical, scaled, orthogonal, opposite, zero-norm, partial-invalid and invalid-reference spectra | Independent dot/norm formula and hand-calculated angles |
| PCA | Controlled covariance/eigenvalues, deterministic complete-case sampling, insufficient and zero-variance samples | Independent NumPy `cov` + `eigvalsh` in `test_pca_rx.py` |
| RX | Full-rank Mahalanobis agreement, singular/rank-one covariance, insufficient samples, planted anomaly | Independent `numpy.linalg.solve` in `test_pca_rx.py`; detection precision/recall in `test_preprocessing.py` |
| Destriping | Known additive/multiplicative stripes; stripe energy decreases and spectral correlation remains high | Synthetic scene and `stripe_energy`/spectral preservation metrics |
| Alignment | Planted integer translations recovered within RMS tolerance | `registration_error` against known shifts |
| Bad pixels | Invalid positions remain NaN when repair is disabled and are repaired only where local estimates exist | Synthetic dead/missing pixels |
| Extended metrics | Invalid fraction, RMS registration error, precision/recall/F1, stripe second-difference energy | Hand-calculated values in `test_extended_metrics.py` |

The scientific-validation directory contains 27 passing tests. The final complete repository run
contains **269 passing tests** with **87.36% coverage** (`pytest-cov`, Python 3.12). The numerical
benchmark reports 16 passing internal cases and two explicitly skipped external tracks when SPy
is unavailable.

## Metrics and what they cannot establish

- **Spectral RMSE/MAE/relative RMSE:** magnitude of spectral distortion in input units or relative
  to reference RMS. They do not establish physical reflectance accuracy without traceable references.
- **Pearson correlation:** linear spectral shape agreement; insensitive to multiplicative scale and
  undefined for constant spectra.
- **Spectral angle (SAM):** shape agreement independent of positive scale; zero-norm and invalid
  spectra are undefined.
- **Valid fraction/invalid fraction:** measurement completeness, not correctness of valid values.
- **Registration RMS error:** translational shift error in pixels; it does not measure nonlinear
  geometric distortion or interpolation-induced spectral changes.
- **Stripe energy:** mean squared second difference of a spatial line profile. It is a screening
  statistic, not proof of a detector artifact; straight scene edges can contribute.
- **Detection precision/recall/F1:** agreement with binary labels. Undefined ratios are NaN; labels
  must themselves be scientifically trustworthy.
- **PCA explained variance/reconstruction error:** variance captured by retained components, not
  proof that a material spectrum is physically correct.
- **RX score:** global PCA-reduced Mahalanobis distance under the stated covariance/rank assumptions;
  it is not a calibrated probability or a local-background detector.

## Independent comparisons

- **NumPy/SciPy:** uniform Savitzky–Golay outputs are compared with SciPy when available. PCA is
  compared with an independent NumPy covariance eigendecomposition; RX with an independent
  covariance solve. These references use the same complete-case samples and parameter settings.
- **Spectral Python (SPy):** `scripts/benchmark.py` can compare spectral-angle values and ENVI BIP
  input through SPy when the optional package is installed. In the current environment SPy was not
  installed, so those tracks are reported `skipped`, not passed. Fake-adapter tests verify the
  benchmark wiring but are not a substitute for an external scientific comparison.
- **ENVI:** a deterministic BIP/HWC fixture is checked through the Spektrify reader and, when SPy
  is available, through SPy's ENVI reader. ENVI is a format, not an algorithm reference.
- **scikit-learn:** no scikit-learn dependency was added. The independent NumPy PCA reference is
  used instead; a scikit-learn comparison remains optional future work.

## Performance and memory audit

`scripts/performance_audit.py` uses fixed seeds, fresh analyzers for each operation, `perf_counter`,
and `tracemalloc`. The following is one informational run on the current macOS/Python 3.12/
NumPy 2.5.5 environment. Times and allocation peaks are hardware/run specific and include
`tracemalloc` overhead; they are not acceptance thresholds and no baseline timing was collected.

| Shape `(C,H,W)` | Operation | Seconds | Peak Python bytes (approx. MiB) |
| --- | --- | ---: | ---: |
| 32×64×64 | bin2 | 0.0013 | 1,257,627 (1.20) |
| 32×64×64 | PCA5 | 0.0008 | 2,204,910 (2.10) |
| 32×64×64 | RX5 | 0.0008 | 2,203,960 (2.10) |
| 64×128×128 | bin2 | 0.0082 | 8,656,228 (8.26) |
| 64×128×128 | PCA5 | 0.0042 | 16,995,088 (16.21) |
| 64×128×128 | RX5 | 0.0037 | 16,995,112 (16.21) |
| 96×192×256 | bin2 | 0.0277 | 38,933,828 (37.13) |
| 96×192×256 | PCA5 | 0.0153 | 76,018,248 (72.49) |
| 96×192×256 | RX5 | 0.0179 | 76,018,272 (72.49) |

No performance regression claim is made without a matched baseline run. The measurements do show
that the largest tested case completes all audited operations without errors; they do not establish
scalability to much larger cubes or GPU/backend equivalence.

## Remaining scientific limitations and recommendations

1. Nonuniform wavelength sampling is rejected for Savitzky–Golay filtering. General nonuniform
   local polynomial fitting should be implemented and independently validated before enabling it.
2. PCA uses complete-case sampling. Missingness not at random can bias components; pairwise-missing
   PCA or a validated imputation model is future work.
3. RX is global and PCA-reduced, with relative eigenvalue regularization. Full-dimensional RX,
   local backgrounds, and anomaly probability calibration are not provided.
4. MSC requires at least two valid bands and a non-degenerate reference. Near-collinear references
   and very small slopes can still be ill-conditioned; uncertainty estimates are not available.
5. Destriping and translational alignment can confuse real scene structure with artifacts and do
   not correct keystone, smile, or nonlinear distortion. Synthetic tests are necessary but not
   sufficient for instrument-specific validation.
6. Synthetic data and optional external tracks do not replace measurements from traceable
   calibration targets or inter-instrument comparisons. SPy/scikit-learn comparisons should be run
   in an environment where those packages are intentionally installed and their versions recorded.
7. Performance should be repeated with matched baseline/current builds and realistic data before
   making optimization or production-readiness claims.
