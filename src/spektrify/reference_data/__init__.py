"""Small analytic reference datasets with equation-derived expected outputs.

Use :func:`load_reference_dataset` in numerical tests or validation notebooks.  The datasets
are deterministic, synthetic scientific references (not measurements of a particular sensor);
see ``README.md`` beside this module for the equations and regeneration command.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

import numpy as np

_PACKAGE = "spektrify.reference_data"


@dataclass(frozen=True)
class ReferenceDataset:
    """A named collection of input arrays and their known expected outputs."""

    name: str
    description: str
    tolerance: float
    arrays: dict[str, np.ndarray]

    def __getitem__(self, key: str) -> np.ndarray:
        return self.arrays[key]


def _read_manifest() -> dict[str, Any]:
    text = files(_PACKAGE).joinpath("manifest.json").read_text(encoding="utf-8")
    return json.loads(text)


def reference_manifest() -> dict[str, Any]:
    """Return the dataset manifest, including array names and numerical tolerances."""
    return _read_manifest()


def reference_dataset_names() -> list[str]:
    """Names of all bundled reference datasets, in manifest order."""
    return [entry["name"] for entry in _read_manifest()["datasets"]]


def load_reference_dataset(name: str) -> ReferenceDataset:
    """Load one dataset, returning copies of its arrays under logical names.

    For example, ``load_reference_dataset('calibration')['expected']`` is the known calibrated
    cube.  Unknown names raise ``KeyError`` with the available names.
    """
    entries = {entry["name"]: entry for entry in _read_manifest()["datasets"]}
    try:
        entry = entries[name]
    except KeyError:
        raise KeyError(f"unknown reference dataset {name!r}; have {sorted(entries)}") from None
    with (
        files(_PACKAGE).joinpath("datasets.npz").open("rb") as stream,
        np.load(stream) as archive,
    ):
        arrays = {
            key: np.array(archive[archive_key], copy=True)
            for key, archive_key in entry["arrays"].items()
        }
    return ReferenceDataset(
        name=name,
        description=entry["description"],
        tolerance=float(entry["tolerance"]),
        arrays=arrays,
    )


def load_reference_arrays(name: str) -> dict[str, np.ndarray]:
    """Convenience wrapper returning only the logical array mapping."""
    return load_reference_dataset(name).arrays


__all__ = [
    "ReferenceDataset",
    "load_reference_arrays",
    "load_reference_dataset",
    "reference_dataset_names",
    "reference_manifest",
]
