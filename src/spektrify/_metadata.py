"""Lossless, JSON-safe metadata and parameter serialization.

NumPy arrays are encoded as base64-encoded C-order bytes rather than decimal lists.  This
preserves float32 values, NaN/Inf payloads, shape and dtype exactly, and keeps large reference
cubes from turning a small provenance record into a huge JSON document.  The tagged dictionary
is intentionally self-describing so pipelines can be reconstructed after a file round trip.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

ARRAY_KEY = "__spektrify_ndarray__"
NONFINITE_FLOAT_KEY = "__spektrify_nonfinite_float__"
METADATA_KEY = "spektrify_metadata"
FORMAT_VERSION = 1


def encode_value(value: Any) -> Any:
    """Convert a parameter/metadata value to JSON-compatible, lossless data."""
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject:
            raise TypeError("object arrays cannot be stored in cube metadata")
        array = np.ascontiguousarray(value)
        return {
            ARRAY_KEY: {
                "dtype": array.dtype.str,
                "shape": list(array.shape),
                "base64": base64.b64encode(array.tobytes()).decode("ascii"),
            }
        }
    if isinstance(value, (float, np.floating)) and not np.isfinite(value):
        token = "nan" if np.isnan(value) else ("inf" if value > 0 else "-inf")
        return {NONFINITE_FLOAT_KEY: token}
    if isinstance(value, np.generic):
        return encode_value(value.item())
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): encode_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode_value(v) for v in value]
    return value


def decode_value(value: Any) -> Any:
    """Inverse of :func:`encode_value`, including tagged NumPy arrays."""
    if isinstance(value, Mapping):
        if NONFINITE_FLOAT_KEY in value:
            token = value[NONFINITE_FLOAT_KEY]
            if token not in ("nan", "inf", "-inf"):
                raise ValueError("invalid non-finite float in metadata")
            return {"nan": float("nan"), "inf": float("inf"), "-inf": float("-inf")}[token]
        if ARRAY_KEY in value:
            payload = value[ARRAY_KEY]
            try:
                dtype = np.dtype(payload["dtype"])
                shape = tuple(int(n) for n in payload["shape"])
                raw = base64.b64decode(payload["base64"], validate=True)
                array = np.frombuffer(raw, dtype=dtype).reshape(shape).copy()
            except (KeyError, TypeError, ValueError, binascii.Error) as e:
                raise ValueError("invalid encoded NumPy array in metadata") from e
            return array
        return {k: decode_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [decode_value(v) for v in value]
    return value


def encode_metadata(meta: Mapping[str, Any]) -> str:
    """Encode a cube metadata mapping as a versioned JSON document."""
    # Import lazily to keep this small module usable by the model and I/O layers.
    from spektrify._json import dumps

    return dumps({"format_version": FORMAT_VERSION, "metadata": dict(meta)})


def decode_metadata(text: str | bytes) -> dict[str, Any]:
    """Decode a document written by :func:`encode_metadata`."""
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    try:
        payload = json.loads(text)
    except (TypeError, json.JSONDecodeError) as e:
        raise ValueError("invalid spektrify metadata JSON") from e
    if not isinstance(payload, dict) or payload.get("format_version") != FORMAT_VERSION:
        raise ValueError("unsupported spektrify metadata format")
    meta = payload.get("metadata", {})
    if not isinstance(meta, dict):
        raise ValueError("spektrify metadata must contain a metadata object")
    return meta


def metadata_from_value(value: Any) -> dict[str, Any]:
    """Read an embedded metadata value from NPZ or HDF5."""
    if isinstance(value, np.ndarray):
        value = value.item()
    if isinstance(value, (str, bytes)):
        return decode_metadata(value)
    raise ValueError("embedded spektrify metadata is not text")
