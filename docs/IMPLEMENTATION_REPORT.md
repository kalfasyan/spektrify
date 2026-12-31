# Implementation report — scientific robustness and validation

## Scope and outcome

This report covers the current working tree of Spektrify. The preliminary audit was treated as a
set of hypotheses, not as proof. The implementation was checked against the source, analytical
examples, independent NumPy/SciPy calculations, and regression tests.

The work added analytical ground-truth tests, deterministic scientific reference data,
quantitative spectral-preservation metrics, explicit invalid-value contracts, algorithm-domain
metadata, preprocessing provenance export, and reproducible benchmark/performance scripts. It also
corrected the confirmed calibration, MSC, peak-wavelength, filtering, flat-field, SAM, PCA, RX,
wavelength-metadata, infinity-propagation, and white-balance issues described in
[SCIENTIFIC_AUDIT.md](SCIENTIFIC_AUDIT.md).

No commit was created. The final working tree contains the changes listed below.

## Confirmed findings and corrections

| Finding | Correction | Regression evidence |
| --- | --- | --- |
| P0 — reflectance calibration accepted invalid/negative reference spans and unsafe parameters | Validate epsilon, saturation and exposure values; require a finite positive `W-D > eps`; invalidate bad references instead of manufacturing plausible reflectance | `tests/scientific_validation/test_calibration.py` |
| P0 — MSC allowed NaN propagation and unsafe zero-reference substitution | Fit each pixel from pairwise-finite bands, enforce `min_valid_bands`, and return NaN for insufficient/degenerate fits | `tests/scientific_validation/test_msc.py` |
| P0 — an all-invalid spectrum could return the first wavelength as its peak | Mask non-finite bands, return NaN when no finite band exists, and define finite ties | `tests/scientific_validation/test_peak_and_invalid.py` |
| P1 — Savitzky–Golay assumed uniform sampling without enforcing it | Validate finite, strictly monotonic, uniformly spaced wavelengths; reject nonuniform axes explicitly; validate filter parameters | `tests/scientific_validation/test_savgol.py` |
| P1 — flat-field gains could amplify invalid measurements | Validate `min_gain`, use finite positive gains, and invalidate non-positive/non-finite gains | `tests/scientific_validation/test_flatfield.py` |
| P1 — analyzer SAM lacked complete reference and invalid-data validation | Validate reference shape/finite values and optional wavelengths; use pairwise-finite spectra; return NaN for undefined angles | `tests/scientific_validation/test_sam.py`, `tests/test_metrics.py` |
| P1 — PCA silently used complete-case samples and misleading degenerate fallbacks | Record sampling/validity metadata, avoid imputation, and return NaN for insufficient/degenerate fits | `tests/scientific_validation/test_pca_rx.py` |
| P1 — RX could be mistaken for full-dimensional or local RX | Document global PCA-reduced RX, limit rank, expose relative regularization, and use stable diagonal solves | `tests/scientific_validation/test_pca_rx.py` |
| P1 — wavelength metadata could be silently discarded on a band-count mismatch | Raise for direct constructor mismatches/non-finite wavelengths; make axis clearing explicit in `with_data()` | `tests/scientific_validation/test_savgol.py` |
| P1 — reference averaging and spectral gradients could propagate infinity | Use finite-only reference averages and omit non-finite gradient differences | `tests/scientific_validation/test_peak_and_invalid.py` |
| P1 — white balance could turn invalid reference bands into fallback gains | Require a finite non-negative target and produce NaN for zero, negative, near-zero, or non-finite reference bands | `tests/scientific_validation/test_registered_steps.py` |

The initial audit regression set had 15 failing tests before the fixes. The original suite had 198
passing tests. The final suite has 269 passing tests: 71 tests were added, including 27 tests in
`tests/scientific_validation/` and 44 supporting contract, ground-truth, metrics, provenance, and
benchmark tests.

## Validation framework and reference data

- `tests/scientific_validation/` contains analytical and synthetic tests for calibration,
  Savitzky–Golay, SNV, MSC, absorbance, SAM, PCA, RX, flat-field correction, destriping,
  registration, bad-pixel repair, registered steps, and extended metrics.
- `tests/scientific_validation/synthetic.py` provides deterministic cubes with known spectral
  signatures, spatial structure, noise, dead pixels, missing bands, saturation, stripes,
  illumination gradients, shifts, and wavelength-dependent response.
- `src/spektrify/reference_data/` contains 33 NumPy arrays and a manifest for eight equation-derived
  datasets. The current files have SHA256 hashes
  `6c7439cd5200bdf656848afaef1576119591dee813e102d1c2d53f2e351cee1c` (`datasets.npz`) and
  `1467f698c057a8f6ea966977ed130297bfe0cbd96c29e69b7fa8d44bf33410f8` (`manifest.json`).
  `scripts/generate_reference_data.py` regenerates them independently of the implementation under
  test.
- `src/spektrify/metrics.py` provides spectral RMSE, MAE, relative RMSE, correlation, spectral
  angle, preservation reports, invalid fraction, registration error, detection scores, and stripe
  energy. Undefined metrics return NaN rather than a misleading perfect score.
- `src/spektrify/algorithms.py`, `src/spektrify/preprocess/base.py`, and
  [algorithms.md](algorithms.md) document spatial, spectral, or combined operation domains and
  invalid-value behavior.
- NPZ and HDF5 writers/readers preserve versioned `spektrify_metadata`, including effective step
  parameters, domains, invalid policies, and losslessly tagged NumPy array parameters.

## Verification executed

The locked `.venv` environment was created with `uvx --from uv==0.8.0 uv sync --locked`.
The following commands were run in that environment:

```bash
.venv/bin/python -m pytest --cov --cov-report=term-missing:skip-covered
# 269 passed; total coverage 87.36%; required 85.0% reached

.venv/bin/ty check
# All checks passed

.venv/bin/ruff check src tests scripts/generate_reference_data.py scripts/benchmark.py scripts/performance_audit.py
.venv/bin/ruff format --check src tests scripts/generate_reference_data.py scripts/benchmark.py scripts/performance_audit.py
# All checks passed; 78 files already formatted

.venv/bin/python scripts/benchmark.py
# 16 passed, 0 failed, 2 skipped

.venv/bin/python scripts/performance_audit.py --output /tmp/spektrify-performance-locked.json
# 9 operations, 0 errors

uv build --out-dir /tmp/spektrify-dist-locked
# source distribution and wheel built successfully

git diff --check
# passed
```

The benchmark's two skipped tracks are Spectral Python and the Spectral Python ENVI cross-reader
track because the `spectral` package is not installed. They are not reported as passing. ENVI's
internal BIP/layout interchange check passed; ENVI is a format, not a preprocessing algorithm
reference. No actual Spectral Python numerical comparison was executed in this environment.

The performance script produced informational current-tree timings and `tracemalloc` allocation
peaks for nine operations on cubes up to `(96, 192, 256)`. See
[SCIENTIFIC_VALIDATION.md](SCIENTIFIC_VALIDATION.md#performance-and-memory-audit) for the measurements.
No matched baseline run was collected, so no performance-regression or production-readiness claim
is made. The initial coverage baseline was also not recorded; the final 87.36% is reported without
inventing a coverage delta.

## Files changed

- Scientific implementation: `src/spektrify/model.py`,
  `src/spektrify/compute/base.py`, `src/spektrify/compute/numpy_backend.py`, and
  `src/spektrify/preprocess/` (`__init__.py`, `base.py`, `_ops.py`, `corrections.py`,
  `references.py`, `spectral.py`, `steps.py`).
- I/O provenance: `src/spektrify/io/writers.py`, `src/spektrify/io/numpy_io.py`, and
  `src/spektrify/io/hdf5_io.py`.
- New validation/support modules: `src/spektrify/_metadata.py`, `algorithms.py`, `benchmark.py`,
  `metrics.py`, and `reference_data/`.
- New scripts: `scripts/generate_reference_data.py`, `scripts/benchmark.py`, and
  `scripts/performance_audit.py`.
- New tests: `tests/scientific_validation/`, `tests/test_benchmark.py`, `tests/test_contracts.py`,
  `tests/test_ground_truth.py`, `tests/test_metrics.py`, and `tests/test_provenance.py`.
- Documentation and CI: `.github/workflows/ci.yml`, `README.md`, `CHANGELOG.md`,
  `CONTRIBUTING.md`, `docs/architecture.md`, `docs/algorithms.md`, `docs/SCIENTIFIC_AUDIT.md`,
  `docs/SCIENTIFIC_VALIDATION.md`, and this report.

## Compatibility and intentional behavior changes

Existing cube layout `(C, H, W)`, registered step names, and the primary public APIs are retained
where practical. New or extended controls include the keyword-only `invalid` policy, MSC
`min_valid_bands`, RX `regularization`, and optional SAM reference wavelengths.

Callers that relied on silent fallback behavior should review these intentional changes:

- invalid calibration/MSC/white-balance references become NaN or raise in strict mode rather than
  becoming plausible finite values;
- nonuniform Savitzky–Golay wavelength axes raise an explicit resampling error;
- all-invalid peak spectra and degenerate PCA/RX fits return NaN instead of fabricated peaks or
  identity/unit outputs;
- direct wavelength-length mismatches and non-finite wavelengths raise;
- `invalid="zero"` substitutes cube values only; it does not silently replace missing scientific
  references.

## Remaining scientific limitations and recommendations

1. Nonuniform Savitzky–Golay sampling is rejected, not supported. General nonuniform local
   polynomial fitting requires a separate implementation and validation.
2. PCA uses deterministic complete-case samples. Missingness not at random can bias components;
   pairwise-missing PCA or validated imputation remains future work.
3. RX is global PCA-reduced Reed–Xiaoli with relative eigenvalue regularization, not
   full-dimensional RX, local RX, or a calibrated anomaly probability.
4. MSC can remain ill-conditioned for near-collinear references or very small slopes; uncertainty
   estimates are not provided.
5. Destriping can confuse genuine scene structure with detector artifacts. Translational alignment
   cannot correct keystone, smile, or general nonlinear geometric distortion.
6. Synthetic data and internal numerical references do not replace traceable instrument
   calibration or inter-instrument validation. Spectral Python and scikit-learn comparisons should
   be run in an intentionally provisioned environment with package versions recorded.
7. Performance should be repeated against a matched baseline and realistic datasets before making
   optimization or production-readiness claims.

Passing tests establish the stated software and numerical behavior. They do not, by themselves,
establish scientific validity for every sensor, scene, or missing-data mechanism.
