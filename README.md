<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.svg">
    <img src="docs/img/logo-light.svg" alt="spektrify" height="96">
  </picture>
</h1>

<p align="center">
  <a href="https://github.com/kalfasyan/spektrify/actions/workflows/ci.yml"><img src="https://github.com/kalfasyan/spektrify/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python%20coverage-%E2%89%A5%2085%25-2ea44f" alt="Python test coverage: CI fails below 85%"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.10%20%E2%80%93%203.13-3776ab?logo=python&amp;logoColor=white" alt="Python 3.10 to 3.13"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-6b5bff" alt="License: GPL-3.0"></a>
  <a href="https://spektrify.vercel.app"><img src="https://img.shields.io/badge/try%20it-online%20demo-ff5a5a" alt="Try the online demo"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/core-NumPy-013243?logo=numpy&amp;logoColor=white" alt="Core in NumPy">
  <img src="https://img.shields.io/badge/UI-Svelte%205-ff3e00?logo=svelte&amp;logoColor=white" alt="UI in Svelte 5">
  <img src="https://img.shields.io/badge/3D-three.js-000000?logo=threedotjs&amp;logoColor=white" alt="3D with three.js">
  <img src="https://img.shields.io/badge/rendering-WebGL2-990000?logo=webgl&amp;logoColor=white" alt="Rendering with WebGL2">
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json" alt="uv"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
</p>

A fast, friendly viewer for multispectral and hyperspectral cubes. It runs in your browser
from a local Python process. Scrub through channels, compare spectra, look at the cube in 3D,
and find sensor artefacts and anomalies without writing plotting code.

![Image view](docs/img/image.jpg)

## Install and run

```bash
uv tool install "spektrify[all] @ git+https://github.com/kalfasyan/spektrify"   # or: pip install …

spektrify view cube.h5          # or .npy .npz .mat .tif, ENVI .hdr + data
spektrify view --demo           # a synthetic scene with planted artefacts
spektrify view                  # empty viewer: use the open dialog or drag & drop a file
spektrify learn                 # interactive lessons on spectral imaging (see below)
```

The lessons also run as a website with no install: the online demo is built from this
repository on every push ([docs/site.md](docs/site.md)).

### Example data

```bash
spektrify demo demo.h5          # synthetic 192×256×96 cube with planted artefacts (or .npz)
spektrify demo raw.h5 --raw     # the same scene as a raw 4×4 snapshot mosaic
```

For real close-range scenes, try [ICVL](https://icvl.cs.bgu.ac.il/pages/researches/hyperspectral-imaging.html)
(.mat v7.3 = HDF5, 31 bands, 400–700 nm; open with `--dataset rad`),
[CAVE](https://www.cs.columbia.edu/CAVE/databases/multispectral/) (one PNG per band) or
[Harvard](https://vision.seas.harvard.edu/hyperspec/download.html).

The UI comes prebuilt inside the package, so you don't need Node. The core needs only NumPy.
The extras add more readers: `hdf5` (h5py), `mat` (scipy), `tiff` (tifffile), or `all`.

To use it on a remote GPU box, run `spektrify view cube.h5 --no-browser` there, then
`ssh -L 8765:localhost:8765 box` and open http://localhost:8765.

### Raw sensor data and preprocessing

```bash
spektrify view raw.h5                               # raw mosaic + its wavelengths: demosaiced on open
spektrify view raw.npy --mosaic 4 --demosaic bilinear   # any 2-D mosaic, full resolution
spektrify view cube.hdr -s calibrate:dark=dark.hdr,white=white.hdr -s bin:2
spektrify steps                                     # list steps and their parameters
```

Steps run in order on the loaded cube. The viewer's **Preprocess** panel edits the same
pipeline live (steps that need a file get a Browse button).

| Step | What it does |
| --- | --- |
| `calibrate` | Reflectance from dark and white references (`dark=`, `white=`: number, spectrum or cube file). Corrects for different exposure times (`exposure=`, `white_exposure=`) and turns clipped pixels into NaN (`saturation=`) |
| `flatfield` | Divide out uneven illumination, from a frame (`frame=`) or a smooth surface estimated from the data |
| `whitebalance` | Equalise bands with a gray patch (`x0,y0,x1,y1`), a reference spectrum or gray-world |
| `badpixels` | Repair hot / dead pixels, dead rows and columns, NaN |
| `destripe` | Remove column / row striping (push-broom) |
| `align` | Register bands to a reference band (phase correlation), or apply `shifts=` from a file |
| `smooth` | Savitzky-Golay smoothing along the spectrum; `deriv=1` or `2` for derivatives |
| `snv`, `msc`, `absorbance` | Per-pixel normalisation, scatter correction, −log10(R) |
| `clip`, `crop`, `bands`, `bin` | Per-band percentile cap, crop, band range, pixel binning |

A typical lab order is `badpixels → calibrate → flatfield → align → destripe → smooth / snv`:

```bash
spektrify view cube.h5 -s badpixels -s calibrate:dark=dark.h5,white=white.h5 \
    -s flatfield:frame=flat.tif -s align:max_shift=4 -s snv
```

In Python, call a step directly to pass arrays: `Calibrate(dark=dark_arr, white=white_arr)(cube)`.
Accepted reference files: `.npy`, `.csv` / `.txt` and every cube format; sizes are checked and
mismatches give a clear error.

Every step also has an explicit `invalid=` policy: `nan` (the default; missing values follow the
step's documented NaN-aware rule), `zero` (replace non-finite values before processing), or
`raise` (reject them). Domains and step-specific rules are available in `spektrify steps --json`
and [docs/algorithms.md](docs/algorithms.md).

### Scientific validation and provenance

```python
from spektrify.metrics import spectral_preservation

report = spectral_preservation(reference.data, processed.data)  # axis=0 for (C, H, W)
print(report["rmse"], report["correlation"], report["spectral_angle"])
```

The metrics use pairwise-finite samples by default; undefined results are NaN rather than a
perfect score. Equation-derived reference datasets and analytical ground-truth tests are in
`src/spektrify/reference_data` and `tests/test_ground_truth.py`. Run the reproducible benchmark
with `python scripts/benchmark.py`; optional Spectral Python and ENVI cross-checks are reported
as skipped when their dependencies are unavailable. See [docs/SCIENTIFIC_AUDIT.md](docs/SCIENTIFIC_AUDIT.md)
for confirmed fixes, [docs/SCIENTIFIC_VALIDATION.md](docs/SCIENTIFIC_VALIDATION.md) for
independent checks and performance measurements, and
[docs/IMPLEMENTATION_REPORT.md](docs/IMPLEMENTATION_REPORT.md) for the final results and remaining
scientific limitations.

`spektrify convert` embeds structured preprocessing records and all effective parameters in
NPZ/HDF5 output, so processed cubes retain their provenance. See
[docs/algorithms.md](docs/algorithms.md#exported-preprocessing-provenance) for the format.

### Jobs from the shell

```bash
spektrify info cube.h5 --json                 # shape, axis, value range, metadata
spektrify quality cube.h5 --strict            # artefact report; exit code 1 if anything is found
spektrify convert raw.h5 clean.npz -s clip -s bands:2,stop=-2   # preprocess and save
```

### From Python or Jupyter

```python
from spektrify import show, load_cube
from spektrify.preprocess import Pipeline

v = show(cube, wavelengths=wl)   # (H, W, C) or (C, H, W); layout is guessed or pass layout="hwc"
v.update(denoised)               # the open tab switches to the new array
show(cube, inline=True)          # embed in the notebook

clean = Pipeline.parse(["clip", "bin:2"]).apply(load_cube("raw.h5"))
```

## What you can do

| View | For |
| --- | --- |
| **Image** | Band, false-colour RGB, PCA, anomaly (RX, PCA residual, spectral roughness), spectral similarity (SAM), per-pixel stats and band math (`(nm(800) - nm(670)) / (nm(800) + nm(670))`). Histogram stretch with presets, gamma, and highlights for clipped, NaN and defect pixels. |
| **Spectra** | Hover any pixel; click to pin it, or draw rectangles, ellipses and freehand regions (mean ± σ). Views: values, shape, derivative, ratio to a reference, z-score against the scene. CSV export. |
| **Line profile** | Drag a line to see the spectral cross-section along it. |
| **Channels** | Every band as a tile with a crosshair linked across all of them. Misregistration, striping and noisy bands stand out. |
| **3D** | Slice cube with cut planes (the x–λ and y–λ faces show keystone, smile and bad columns), GPU volume rendering (MIP or composite), and pixels as a PCA point cloud. Click a point to pin its pixel. |
| **Quality** | Automatic checks for low SNR, decorrelated bands, column and row striping, dead or hot lines, NaN/Inf and saturation. Every chart links back to the band it is about. |
| **Learn** | A hands-on computer-vision course in 39 lessons, taught on spectral images, from basics (pixels, colour, how cameras and spectral imagers capture images, histograms, thresholds) through intermediate (convolution, edges, Fourier, morphology, calibration) to advanced (features, geometry, clustering, unmixing, classification, evaluation, CNNs, transformers). Each step drives the real viewer; click pixels, find bands, answer quick questions, flip preprocessing Before / After, and follow the reading list from the classic textbooks. |

Press `?` in the app for all keyboard shortcuts. The most used ones: `← →` change band,
`Space` plays through the bands, and `B C P N S M` switch display modes.

| | |
| --- | --- |
| ![Channels](docs/img/channels.jpg) | ![Quality](docs/img/quality.jpg) |
| ![Slice cube](docs/img/cube.jpg) | ![PCA cloud](docs/img/cloud.jpg) |

## Architecture

The project is built so any layer can be replaced without touching the others:

- **Readers and demosaicing** (`spektrify/io`): each file format is one small module registered
  by suffix. Demosaicing methods are registered by name.
- **Preprocessing** (`spektrify/preprocess`): steps are small dataclasses. Registering one makes
  it available in Python, the CLI and the viewer at once.
- **Compute backend** (`spektrify/compute`): an `Analyzer` protocol with a NumPy reference
  implementation. A Rust/PyO3 or GPU version only has to register itself.
- **API** (`spektrify/server/routes.py`): transport-free handlers. The stdlib HTTP adapter is a
  thin shell around them.
- **Lessons** (`spektrify/learn`): plain TOML files validated in Python; the UI runs any of
  them, so adding a lesson needs no code ([docs/learn.md](docs/learn.md)).
- **Online demo** (`spektrify/server/snapshot.py`, `frontend/src/lib/static/`): the API's
  answers for the lessons are saved to files, and the same UI reads them in the browser
  instead of calling a server ([docs/site.md](docs/site.md)).
- **UI** (`frontend/`): Svelte for panels and state. The WebGL image renderer and the three.js
  3D engine are framework-free modules.

[docs/architecture.md](docs/architecture.md) covers the module boundaries and the API
contract. [CONTRIBUTING.md](CONTRIBUTING.md) covers the dev setup (uv, ruff, ty, pytest, the
UI build), and [docs/releasing.md](docs/releasing.md) covers versions and releases.

## License

GPL-3.0. Bundles [three.js](https://threejs.org) (MIT).
