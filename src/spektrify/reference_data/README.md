# Analytic scientific reference data

These small, deterministic datasets are intended for numerical regression tests and external
validation. They are synthetic references generated from equations, not measurements attributed
to a particular instrument. No downloaded data or proprietary ENVI output is required.

Regenerate both `datasets.npz` and `manifest.json` from the repository root:

```bash
python scripts/generate_reference_data.py
```

The generator uses only NumPy and the standard library. It does not call the spektrify
implementations, so the expected outputs remain an independent check. `manifest.json` maps
logical names (for example `input` and `expected`) to arrays in the NPZ file and records a
numerical tolerance for each dataset.

| Dataset | Known truth |
| --- | --- |
| `calibration` | `(raw − dark) / (white − dark)` for three bands |
| `binning` | Exact 2×2 block means; NaN and Inf are omitted from a block mean |
| `smooth` | A quadratic is reproduced by an order-2 Savitzky–Golay filter; derivative is `(2 − x) / 25` per nm |
| `snv` | Proportional spectra have the same zero-mean, unit-population-standard-deviation result; a flat spectrum is undefined |
| `msc` | Pixels constructed as `a + b × reference` recover `reference` |
| `absorbance` | `−log10(max(reflectance, 1e-4))`, including zero reflectance |
| `metrics` | Scalar-Python RMSE, MAE, relative RMSE, Pearson correlation, spectral angle and reference RMS |
| `envi` | A BIP/HWC array and its known CHW representation, with wavelengths |

The datasets use float32 inputs to match the cube API. Tests should use the manifest tolerance
(or a slightly looser tolerance for float32 matrix operations), and should also include
hand-calculated edge cases for invalid values and undefined metrics.
