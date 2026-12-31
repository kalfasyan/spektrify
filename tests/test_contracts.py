"""Scientific contracts: domains and explicit invalid-value handling."""

from __future__ import annotations

import numpy as np
import pytest

from spektrify.algorithms import algorithm_catalog, algorithm_domain, algorithm_domains
from spektrify.compute import capture, imageops
from spektrify.model import Cube
from spektrify.preprocess import DOMAINS, Pipeline, make_step, step_schema

BUILTINS = {
    "badpixels",
    "flatfield",
    "whitebalance",
    "destripe",
    "align",
    "smooth",
    "snv",
    "msc",
    "absorbance",
    "clip",
    "calibrate",
    "crop",
    "bands",
    "bin",
}


def test_every_builtin_step_declares_domain_and_invalid_contract() -> None:
    schemas = {s["name"]: s for s in step_schema()}
    assert schemas.keys() >= BUILTINS
    for name in BUILTINS:
        schema = schemas[name]
        assert schema["domain"] in DOMAINS
        assert schema["invalid_handling"]
        invalid = next(p for p in schema["params"] if p["name"] == "invalid")
        assert invalid["choices"] == ["nan", "zero", "raise"]
        assert invalid["default"] == "nan"


@pytest.mark.parametrize("name", sorted(BUILTINS))
def test_every_builtin_step_can_explicitly_reject_invalid_values(name: str) -> None:
    cube = Cube(np.full((10, 16, 16), np.nan, dtype=np.float32))
    with pytest.raises(ValueError, match="NaN or Inf"):
        make_step(name, {"invalid": "raise"})(cube)


def test_invalid_nan_zero_and_raise_are_different_explicit_operations() -> None:
    cube = Cube(np.array([[[1.0, np.inf], [np.nan, 4.0]]], dtype=np.float32))
    common = {"percentile": 100, "clip_negatives": False}
    nan_out = make_step("clip", {**common, "invalid": "nan"})(cube)
    assert np.isnan(nan_out.data[0, 0, 1]) and np.isnan(nan_out.data[0, 1, 0])
    zero_out = make_step("clip", {**common, "invalid": "zero"})(cube)
    np.testing.assert_array_equal(zero_out.data, [[[1.0, 0.0], [0.0, 4.0]]])
    with pytest.raises(ValueError, match="invalid must be"):
        make_step("clip", {**common, "invalid": "sometimes"})


def test_pipeline_records_effective_invalid_policy() -> None:
    cube = Cube(np.array([[[1.0, np.nan], [3.0, 4.0]]], dtype=np.float32))
    out = Pipeline.parse(["bin:2,invalid=zero"]).apply(cube)
    assert np.isfinite(out.data).all()
    record = out.meta["preprocessing_steps"][0]
    assert record["params"]["invalid"] == "zero"
    assert record["domain"] == "spatial"
    assert record["invalid_handling"]


def test_algorithm_catalog_covers_public_compute_functions() -> None:
    domains = algorithm_domains()
    for name in imageops.BANDMATH_FUNCTIONS:
        assert f"compute.imageops.{name}" in domains
    for name in capture.BANDMATH_FUNCTIONS:
        assert f"compute.capture.{name}" in domains
    for name in (
        "pca",
        "project",
        "rx",
        "pca_residual",
        "spectral_angle",
        "spectral_gradient",
        "summary_map",
        "band_math",
        "region_stats",
        "line_profile",
        "volume",
        "thumbnails",
    ):
        assert f"compute.{name}" in domains
    assert algorithm_domain("preprocess.clip") == "spatial"
    assert algorithm_domain("compute.pca") == "spectral"
    assert algorithm_domain("io.demosaic.bilinear") == "both"
    assert {row["name"] for row in algorithm_catalog()} == set(domains)


def test_algorithm_lookup_supports_unique_bare_names_and_explains_errors() -> None:
    assert algorithm_domain("pca") == "spectral"
    with pytest.raises(KeyError, match="unknown algorithm"):
        algorithm_domain("not-an-algorithm")
    with pytest.raises(KeyError, match="ambiguous"):
        algorithm_domain("spectral_angle")
