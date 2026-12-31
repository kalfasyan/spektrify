"""Reproducibility tests for the analytic and ENVI benchmark tracks."""

from __future__ import annotations

import builtins
import json
import sys
import types

import numpy as np

import spektrify.benchmark as benchmark_module
from spektrify._json import dumps
from spektrify.benchmark import main, run_benchmark, write_envi_fixture
from spektrify.io import load_cube
from spektrify.metrics import spectral_angle as local_spectral_angle
from spektrify.reference_data import load_reference_arrays


def test_benchmark_is_deterministic_and_has_no_internal_failures() -> None:
    first = run_benchmark(external=False)
    second = run_benchmark(external=False)
    assert dumps(first) == dumps(second)
    assert first["summary"]["failed"] == 0
    assert all(case["status"] == "passed" for case in first["cases"])
    assert first["external"]["spectral_python"]["status"] == "skipped"


def test_envi_fixture_has_known_layout_and_wavelengths(tmp_path) -> None:
    header = write_envi_fixture(tmp_path)
    expected = load_reference_arrays("envi")
    cube = load_cube(header)
    np.testing.assert_allclose(cube.data, expected["expected"])
    np.testing.assert_allclose(cube.axis, expected["wavelengths"])


def test_benchmark_cli_writes_machine_readable_report(tmp_path) -> None:
    output = tmp_path / "benchmark.json"
    assert main(["--no-external", "--output", str(output)]) == 0
    report = json.loads(output.read_text())
    assert report["schema_version"] == 1
    assert report["summary"]["failed"] == 0


def test_external_checks_use_spy_angle_and_envi_reader_when_available(monkeypatch) -> None:
    spectral = types.ModuleType("spectral")
    spectral.__path__ = []  # mark the fake module as a package
    algorithms = types.ModuleType("spectral.algorithms")

    class FakeImage:
        def read_bands(self) -> np.ndarray:
            return load_reference_arrays("envi")["input"]

    spectral.open_image = lambda _path: FakeImage()  # ty: ignore[missing-attribute]

    def fake_angle(reference, cube):
        return local_spectral_angle(np.broadcast_to(reference, cube.shape), cube, axis=-1)

    algorithms.spectral_angle = fake_angle  # ty: ignore[missing-attribute]
    spectral.algorithms = algorithms  # ty: ignore[missing-attribute]
    monkeypatch.setitem(sys.modules, "spectral", spectral)
    monkeypatch.setitem(sys.modules, "spectral.algorithms", algorithms)

    result = benchmark_module._external_checks()
    assert result["spectral_python"]["status"] == "passed", result
    assert result["envi"]["status"] == "passed", result


def test_external_checks_report_missing_spy_as_skipped(monkeypatch) -> None:
    real_import = builtins.__import__

    def blocked_import(name, *args, **kwargs):
        if name == "spectral" or name.startswith("spectral."):
            raise ImportError("blocked for test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked_import)
    result = benchmark_module._external_checks()
    assert result["spectral_python"]["status"] == "skipped"
    assert result["envi"]["status"] == "skipped"


def test_external_checks_report_adapter_failure(monkeypatch) -> None:
    spectral = types.ModuleType("spectral")
    spectral.__path__ = []
    algorithms = types.ModuleType("spectral.algorithms")

    class FakeImage:
        def read_bands(self) -> np.ndarray:
            return load_reference_arrays("envi")["input"]

    spectral.open_image = lambda _path: FakeImage()  # ty: ignore[missing-attribute]

    def broken_angle(_reference, _cube):
        raise RuntimeError("incompatible adapter")

    algorithms.spectral_angle = broken_angle  # ty: ignore[missing-attribute]
    spectral.algorithms = algorithms  # ty: ignore[missing-attribute]
    monkeypatch.setitem(sys.modules, "spectral", spectral)
    monkeypatch.setitem(sys.modules, "spectral.algorithms", algorithms)
    result = benchmark_module._external_checks()
    assert result["spectral_python"]["status"] == "failed"
    assert "incompatible adapter" in result["spectral_python"]["error"]
