"""Structured preprocessing provenance and lossless parameter export."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from spektrify._metadata import (
    ARRAY_KEY,
    NONFINITE_FLOAT_KEY,
    decode_metadata,
    decode_value,
    encode_metadata,
    encode_value,
    metadata_from_value,
)
from spektrify.io import load_cube, save_cube
from spektrify.model import Cube
from spektrify.preprocess import Pipeline
from spektrify.preprocess.steps import Calibrate


def test_array_metadata_codec_preserves_dtype_shape_and_nonfinite_values() -> None:
    array = np.array([1.0, np.nan, np.inf, -np.inf], dtype=np.float32)
    decoded = decode_value(encode_value(array))
    assert decoded.dtype == array.dtype
    assert decoded.shape == array.shape
    np.testing.assert_array_equal(decoded, array)
    for value in (float("nan"), float("inf"), float("-inf")):
        restored = decode_value(encode_value(value))
        assert np.isfinite(restored) == np.isfinite(value)
        if np.isnan(value):
            assert np.isnan(restored)
        else:
            assert restored == value
    with pytest.raises(ValueError, match="non-finite float"):
        decode_value({NONFINITE_FLOAT_KEY: "invalid"})


def test_pipeline_records_contain_effective_parameters_and_contracts() -> None:
    cube = Cube(np.arange(16, dtype=np.float32).reshape(2, 2, 4))
    out = Pipeline.parse(["calibrate:dark=1,white=3", "bin:2"]).apply(cube)
    records = out.meta["preprocessing_steps"]
    assert [r["name"] for r in records] == ["calibrate", "bin"]
    assert records[0]["params"]["eps"] == 1e-6
    assert records[0]["params"]["invalid"] == "nan"
    assert records[0]["domain"] == "spectral"
    assert records[1]["domain"] == "spatial"
    assert "preprocessing_steps" in out.json_meta()
    assert (
        "labels"
        not in Cube(
            np.zeros((1, 2, 2), dtype=np.float32), meta={"labels": np.zeros((2, 2))}
        ).json_meta()
    )


@pytest.mark.parametrize("suffix", [".npz", ".h5"])
def test_processed_cube_exports_and_restores_array_parameters(tmp_path, suffix: str) -> None:
    if suffix == ".h5":
        pytest.importorskip("h5py")
    raw = Cube(np.arange(16, dtype=np.float32).reshape(2, 2, 4))
    dark = np.array([1.0, 2.0], dtype=np.float32)
    white = np.array([5.0, 6.0], dtype=np.float32)
    processed = Calibrate(dark=dark, white=white)(raw)
    assert "__spektrify_ndarray__" in processed.meta["preprocessing_steps"][0]["params"]["dark"]
    path = save_cube(processed, tmp_path / f"processed{suffix}")
    restored_cube = load_cube(path)
    records = restored_cube.meta["preprocessing_steps"]
    restored_pipeline = Pipeline.from_json(records)
    # The exported record remains JSON-safe, while make_step decodes arrays for reuse.
    assert isinstance(records[0]["params"]["dark"], dict)
    restored = restored_pipeline.apply(raw)
    np.testing.assert_allclose(restored.data, processed.data, rtol=1e-6, atol=1e-6)
    np.testing.assert_array_equal(
        decode_value(restored.meta["preprocessing_steps"][0]["params"]["dark"]), dark
    )


def test_metadata_codec_round_trip_and_malformed_inputs() -> None:
    meta = {"path": str(Path("reference.npy")), "count": np.int64(2)}
    encoded = encode_metadata(meta)
    assert decode_metadata(encoded) == {"path": "reference.npy", "count": 2}
    assert metadata_from_value(np.asarray(encoded)) == {"path": "reference.npy", "count": 2}
    assert decode_value(encode_value({"path": Path("x"), "items": (1, 2)})) == {
        "path": "x",
        "items": [1, 2],
    }
    with pytest.raises(TypeError, match="object arrays"):
        encode_value(np.array([object()], dtype=object))
    with pytest.raises(ValueError, match="invalid encoded"):
        decode_value({ARRAY_KEY: {}})
    with pytest.raises(ValueError, match="invalid spektrify metadata JSON"):
        decode_metadata("not JSON")
    with pytest.raises(ValueError, match="unsupported"):
        decode_metadata(json.dumps({"format_version": 99}))
    with pytest.raises(ValueError, match="metadata object"):
        decode_metadata(json.dumps({"format_version": 1, "metadata": []}))
    with pytest.raises(ValueError, match="not text"):
        metadata_from_value(42)
