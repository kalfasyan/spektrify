"""Reproducible numerical benchmarks against analytic references and external tools.

Run ``python scripts/benchmark.py`` from a source checkout.  Analytic NumPy/spektrify checks
always run.  If Spectral Python is installed, two optional tracks are added:
``spectral_python`` compares spectral-angle values, and ``envi`` compares ENVI BIP interchange
through both readers.  Missing optional dependencies are reported as ``skipped``; failures are
reported as ``failed`` and make the CLI exit non-zero.

ENVI is a cube interchange format, not a preprocessing algorithm.  The ENVI track therefore
checks standards-compliant data/layout agreement rather than claiming an ENVI algorithm speed
or accuracy comparison.
"""

from __future__ import annotations

import argparse
import importlib
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from spektrify._json import dumps
from spektrify.io import load_cube
from spektrify.metrics import spectral_preservation
from spektrify.model import Cube
from spektrify.preprocess import make_step
from spektrify.reference_data import load_reference_arrays

SCHEMA_VERSION = 1


def _case(
    name: str, actual: np.ndarray, expected: np.ndarray, tolerance: float, *, axis: int = 0
) -> dict[str, Any]:
    actual = np.asarray(actual, dtype=np.float64)
    expected = np.asarray(expected, dtype=np.float64)
    if actual.shape != expected.shape:
        return {
            "name": name,
            "status": "failed",
            "error": f"shape mismatch: {actual.shape} != {expected.shape}",
            "max_abs_error": float("inf"),
            "tolerance": tolerance,
        }
    error = np.abs(actual - expected)
    same = (actual == expected) | (np.isnan(actual) & np.isnan(expected))
    finite = np.isfinite(error)
    max_error = float(error[finite].max()) if finite.any() else 0.0
    if np.any(~finite & ~same):
        max_error = float("inf")
    passed = bool(np.all(same | (error <= tolerance)))
    result: dict[str, Any] = {
        "name": name,
        "status": "passed" if passed else "failed",
        "max_abs_error": max_error,
        "tolerance": tolerance,
    }
    if np.isfinite(expected).all() and np.isfinite(actual).all():
        result["preservation"] = spectral_preservation(expected, actual, axis=axis)
    return result


def _run_case(name: str, fn: Any, expected: np.ndarray, tolerance: float) -> dict[str, Any]:
    try:
        return _case(name, fn(), expected, tolerance)
    except Exception as e:  # a benchmark reports failures instead of hiding them
        return {"name": name, "status": "failed", "error": f"{type(e).__name__}: {e}"}


def _internal_cases() -> list[dict[str, Any]]:
    cases = []
    a = load_reference_arrays("calibration")
    cases.append(
        _run_case(
            "calibration",
            lambda: (
                make_step("calibrate", {"dark": a["dark"], "white": a["white"]})(
                    Cube(a["input"])
                ).data
            ),
            a["expected"],
            1e-6,
        )
    )
    a = load_reference_arrays("binning")
    cases.append(
        _run_case(
            "binning",
            lambda: make_step("bin", {"factor": 2})(Cube(a["input"])).data,
            a["expected"],
            1e-6,
        )
    )
    cases.append(
        _run_case(
            "binning_invalid",
            lambda: make_step("bin", {"factor": 2})(Cube(a["invalid_input"])).data,
            a["invalid_expected"],
            1e-6,
        )
    )
    a = load_reference_arrays("smooth")
    cube = Cube(a["input"], a["wavelengths"])
    cases.append(
        _run_case(
            "smooth",
            lambda: make_step("smooth", {"window": 5, "order": 2})(cube).data,
            a["expected"],
            2e-5,
        )
    )
    cases.append(
        _run_case(
            "smooth_derivative",
            lambda: make_step("smooth", {"window": 5, "order": 2, "deriv": 1})(cube).data,
            a["derivative_expected"],
            2e-5,
        )
    )
    a = load_reference_arrays("snv")
    cases.append(
        _run_case("snv", lambda: make_step("snv", {})(Cube(a["input"])).data, a["expected"], 2e-5)
    )
    a = load_reference_arrays("msc")
    cases.append(
        _run_case(
            "msc",
            lambda: make_step("msc", {"reference": a["reference"]})(Cube(a["input"])).data,
            a["expected"],
            2e-5,
        )
    )
    a = load_reference_arrays("absorbance")
    cases.append(
        _run_case(
            "absorbance",
            lambda: make_step("absorbance", {})(Cube(a["input"])).data,
            a["expected"],
            1e-6,
        )
    )
    a = load_reference_arrays("metrics")
    report = spectral_preservation(a["reference"], a["processed"])
    for key, expected_key in (
        ("rmse", "rmse"),
        ("mae", "mae"),
        ("relative_rmse", "relative_rmse"),
        ("correlation", "correlation"),
        ("spectral_angle", "angle"),
        ("reference_rms", "reference_rms"),
        ("valid_fraction", "valid_fraction"),
    ):
        cases.append(_case(f"metrics_{key}", np.asarray(report[key]), a[expected_key], 2e-5))
    return cases


def write_envi_fixture(directory: str | Path) -> Path:
    """Write the deterministic ENVI BIP fixture and return its ``.hdr`` path."""
    a = load_reference_arrays("envi")
    directory = Path(directory)
    header = directory / "reference.hdr"
    data = directory / "reference.img"
    a["input"].tofile(data)
    wavelengths = ", ".join(f"{float(v):g}" for v in a["wavelengths"])
    header.write_text(
        "ENVI\n"
        f"samples = {a['input'].shape[1]}\n"
        f"lines = {a['input'].shape[0]}\n"
        f"bands = {a['input'].shape[2]}\n"
        "header offset = 0\n"
        "file type = ENVI Standard\n"
        "data type = 4\n"
        "interleave = bip\n"
        "byte order = 0\n"
        f"wavelength = {{{wavelengths}}}\n"
        "wavelength units = Nanometers\n",
        encoding="utf-8",
    )
    return header


def _envi_spektrify_check(header: Path) -> dict[str, Any]:
    a = load_reference_arrays("envi")
    cube = load_cube(header)
    return _case("envi_spektrify", cube.data, a["expected"], 1e-6)


def _external_checks() -> dict[str, Any]:
    try:
        spectral = importlib.import_module("spectral")
    except ImportError:
        reason = "Spectral Python is not installed; install 'spectral' to enable external tracks"
        return {
            "spectral_python": {"status": "skipped", "reason": reason},
            "envi": {"status": "skipped", "reason": reason},
        }

    with tempfile.TemporaryDirectory(prefix="spektrify-benchmark-") as directory:
        header = write_envi_fixture(directory)
        envi_result: dict[str, Any] = {"spektrify": _envi_spektrify_check(header)}
        try:
            image = spectral.open_image(str(header))
            actual = np.asarray(image.read_bands())
            expected = load_reference_arrays("envi")["input"]
            envi_result["spectral_python"] = _case(
                "envi_spectral_python", actual, expected, 1e-6, axis=-1
            )
            envi_result["status"] = (
                "passed"
                if envi_result["spektrify"]["status"] == "passed"
                and envi_result["spectral_python"]["status"] == "passed"
                else "failed"
            )
        except Exception as e:
            envi_result["status"] = "failed"
            envi_result["error"] = f"{type(e).__name__}: {e}"

        spy_result: dict[str, Any] = {}
        try:
            spy_spectral_angle = importlib.import_module("spectral.algorithms").spectral_angle

            a = load_reference_arrays("metrics")
            # Spectral Python uses HWC cubes and one reference spectrum.
            reference = a["reference"][:, 0, 0]
            processed_hwc = a["processed"].transpose(1, 2, 0)
            actual = np.asarray(spy_spectral_angle(reference, processed_hwc))
            spy_result = _case("spectral_python_angle", actual, a["angle"], 2e-5)
        except ImportError as e:
            spy_result = {
                "status": "skipped",
                "reason": f"Spectral Python angle API unavailable: {e}",
            }
        except Exception as e:
            spy_result = {"status": "failed", "error": f"{type(e).__name__}: {e}"}
    return {"spectral_python": spy_result, "envi": envi_result}


def run_benchmark(*, external: bool = True) -> dict[str, Any]:
    """Run deterministic numerical checks and return a JSON-serializable report."""
    cases = _internal_cases()
    with tempfile.TemporaryDirectory(prefix="spektrify-benchmark-") as directory:
        envi_header = write_envi_fixture(directory)
        cases.append(_envi_spektrify_check(envi_header))
    external_results = (
        _external_checks()
        if external
        else {
            "spectral_python": {"status": "skipped", "reason": "external checks disabled"},
            "envi": {"status": "skipped", "reason": "external checks disabled"},
        }
    )
    # The spektrify ENVI check is already in ``cases``; count only external leaf checks here.
    all_results = [*cases, external_results["spectral_python"]]
    envi = external_results["envi"]
    if isinstance(envi.get("spectral_python"), dict):
        all_results.append(envi["spectral_python"])
    elif "error" in envi or "spektrify" not in envi:
        all_results.append(envi)
    summary = {
        "passed": sum(r.get("status") == "passed" for r in all_results),
        "failed": sum(r.get("status") == "failed" for r in all_results),
        "skipped": sum(r.get("status") == "skipped" for r in all_results),
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "seed": 0,
        "cases": cases,
        "external": external_results,
        "summary": summary,
    }


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point used by ``scripts/benchmark.py``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-external", action="store_true", help="skip Spectral Python/ENVI cross-checks"
    )
    parser.add_argument("--output", type=Path, help="also write the JSON report to this path")
    args = parser.parse_args(argv)
    report = run_benchmark(external=not args.no_external)
    text = dumps(report, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if report["summary"]["failed"] else 0


if __name__ == "__main__":  # pragma: no cover - exercised through the script/CLI
    raise SystemExit(main())


__all__ = ["main", "run_benchmark", "write_envi_fixture"]
