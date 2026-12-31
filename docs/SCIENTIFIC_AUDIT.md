# Scientific robustness, code audit and remediation

## Scope and method

This audit covers the cube model, preprocessing, NumPy compute backend, I/O provenance, and the
validation/benchmark tooling. Findings from the preliminary report were treated as hypotheses:
each was checked against the current implementation and a minimal regression test before a fix.
The initial audit regression set contained 15 failing tests; the original suite had 198 passing
tests before this work. No initial coverage, lint, or type-check baseline was recorded, so those
numbers are not inferred.

Array convention: cubes are `(C, H, W)` float32 in memory, wavelengths are `(C,)`, and compute
maps are `(H, W)` or `(k, H, W)`. NaN and infinity are both invalid measurements. Public APIs
were preserved where practical; intentional validation changes are listed below.

## Confirmed findings and corrections

| ID | Severity | Finding and mathematical/numerical consequence | Correction and regression evidence |
| --- | --- | --- | --- |
| P0-1 | Critical | `Calibrate` accepted `W < D` and used `abs(W-D)`, producing negative or otherwise implausible reflectance. Invalid references and invalid epsilon/exposure/saturation parameters were not consistently rejected. See `src/spektrify/preprocess/steps.py:52-110`. | Require finite `eps > 0`, finite non-negative saturation, finite positive exposure pairs, and `W-D > eps`. Invalid references become NaN; strict mode rejects them. `I=D → 0`, `I=W → 1` for valid references. Tests: `tests/scientific_validation/test_calibration.py`. |
| P0-2 | Critical | MSC originally used ordinary means/regression, allowing one NaN to invalidate a whole fit; the interim zero-reference substitution could change the fitted model. See `src/spektrify/preprocess/_ops.py:244-283` and `spectral.py:81-101`. | Fit `x=a+b·ref` per pixel using only pairwise-finite bands, require configurable `min_valid_bands` (default 2), preserve invalid input positions, and return NaN for insufficient/degenerate fits. Missing references are never replaced by zero. Tests: `test_msc.py`. |
| P0-3 | Critical | `_summary("argmax")` used `argmax` on `-inf`-filled data, so an all-invalid spectrum returned the first wavelength; infinity could also win a peak. See `src/spektrify/compute/numpy_backend.py:656-674`. | Mask non-finite bands, return NaN when no finite band exists, and use the first wavelength for finite ties. Summary mean/std/max now use the same invalid-value convention. Test: `test_peak_and_invalid.py`. |
| P1-1 | High | Smooth used `mean(diff(wavelengths))` and uniform band coordinates. Nonuniform or nonmonotonic axes therefore produced incorrectly scaled derivatives instead of an explicit error. See `src/spektrify/preprocess/spectral.py:27-62` and `_ops.py:197-231`. | Validate finite, strictly monotonic, uniformly spaced axes; reject nonuniform sampling with a resampling message. Validate window/order/derivative/delta. Uniform results are checked against SciPy `savgol_filter`. Tests: `test_savgol.py`. |
| P1-2 | High | `normalise_gain` could turn zero/negative/non-finite gains into a small positive divisor, causing noise amplification. `min_gain` was not validated. See `_ops.py:128` and `preprocess/corrections.py:57-91`. | Compute medians over finite positive gains only; invalidate non-positive/non-finite gains; require `0 < min_gain <= 1`; floor only low positive gains. Scalar and per-band frames are supported. Tests: `test_flatfield.py`. |
| P1-3 | High | Analyzer SAM lacked reference length/finite/wavelength validation and discarded every pixel with any invalid band. See `src/spektrify/compute/numpy_backend.py:421`. | Delegate to the pairwise-finite metrics implementation, validate reference shape/finite values and optional wavelength compatibility, and return NaN for zero-norm/all-invalid spectra. Tests: `test_sam.py` and `tests/test_metrics.py`. |
| P1-4 | High | PCA silently used complete-case samples and returned identity components/unit eigenvalues for insufficient or zero-variance data. Complete-case sampling can bias missing-data patterns; imputation was not scientifically validated. See `numpy_backend.py:293-369`. | Record `n_samples`, `missing_policy`, and `valid`; return NaN arrays for insufficient/degenerate fits; remove silent imputation. Independent covariance eigendecomposition and missing-pattern tests are in `test_pca_rx.py`. Complete-case bias remains documented. |
| P1-5 | High | RX was a global PCA-reduced detector with an undocumented fixed floor; it could be mistaken for full-dimensional or local RX. See `numpy_backend.py:371-401`. | Limit components by sample rank, expose relative `regularization`, use diagonal solves in the retained PCA basis, and return NaN for invalid fits. Full-rank results are checked against an independent covariance solve. Tests: `test_pca_rx.py`. |
| P1-6 | Medium | A wavelength length mismatch was silently converted to `None`, hiding metadata errors. See `src/spektrify/model.py:29-45`. | Direct construction now raises for length mismatch or non-finite wavelengths. `Cube.with_data()` explicitly clears an old axis only when a caller intentionally changes band count without supplying a replacement. Test: `test_savgol.py`. |
| P1-7 | Medium | Reference averaging and spectral gradients could propagate infinity as a numeric value. See `src/spektrify/preprocess/references.py:29-32` and `numpy_backend.py:133-135,459-470`. | Average only finite reference values and omit non-finite gradient differences; empty sample means and one-band gradients have explicit invalid behavior. Test: `test_peak_and_invalid.py`. |
| P1-8 | Medium | White balance could convert zero, negative, near-zero, or non-finite reference bands into a unit/fallback gain, silently leaving an invalid band plausible. `target` also accepted NaN and negative values. See `src/spektrify/preprocess/_ops.py:148-163` and `corrections.py:101-141`. | Require a finite non-negative target; only finite reference bands greater than 1e-12 receive `target/ref`, while invalid bands become NaN. The exact-gain and invalid-reference regression test is `tests/scientific_validation/test_registered_steps.py`. |

## Findings not confirmed as universal bugs

- The existing planted-defect tests were useful, but they did not establish universal correctness
  of destriping or registration. New tests measure stripe energy, planted-shift RMS error, and
  spectral preservation. Destriping can still confuse scene structure with detector stripes;
  translational alignment cannot correct keystone, smile, or nonlinear distortion.
- ENVI is an interchange format, not a preprocessing algorithm. The benchmark checks ENVI
  BIP/layout interchange and optional Spectral Python reader/angle agreement; it does not claim
  an ENVI algorithm accuracy or speed comparison.
- Nonuniform Savitzky–Golay sampling is not implemented. It is rejected explicitly rather than
  silently approximated; general nonuniform local polynomial fitting remains future work.
- Complete-case PCA is a documented sampling strategy, not a missing-data-unbiased estimator.
  Pairwise-missing PCA and validated imputation are not claimed.
- RX is global and PCA-reduced. Full-dimensional RX, local RX, and uncertainty quantification are
  outside the current implementation.

## Reproduction and remaining work

```bash
.venv/bin/python -m pytest tests/scientific_validation
.venv/bin/python scripts/benchmark.py --no-external
.venv/bin/python scripts/performance_audit.py
```

The final numerical results, independent comparisons, performance measurements, and unresolved
limitations are recorded in [SCIENTIFIC_VALIDATION.md](SCIENTIFIC_VALIDATION.md) and the
[implementation report](IMPLEMENTATION_REPORT.md). Software tests passing does not by itself
establish scientific validity or production readiness.
