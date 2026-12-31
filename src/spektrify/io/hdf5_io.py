"""HDF5 reader (also MATLAB v7.3 files). Recognises raw snapshot-mosaic frames."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from spektrify._metadata import METADATA_KEY, metadata_from_value
from spektrify.io._common import WAVELENGTH_KEYS, pick_cube_key, pick_wavelengths
from spektrify.io.base import RawArray, register_reader


class HDF5Reader:
    suffixes: tuple[str, ...] = (".h5", ".hdf5", ".he5")

    def read(self, path: Path, *, dataset: str | None = None) -> RawArray:
        import h5py

        with h5py.File(path, "r") as f:
            shapes: dict[str, tuple[int, ...]] = {}
            small: dict[str, np.ndarray] = {}

            def visit(name: str, obj: Any) -> None:
                if isinstance(obj, h5py.Dataset) and obj.dtype.kind in "iufb":
                    shapes[name] = tuple(obj.shape)
                    if obj.ndim <= 2 and obj.size <= 4096:
                        small[name] = obj[()]

            f.visititems(visit)
            tile = None
            if dataset is None and len(shapes.get("mosaic_image", ())) == 2:
                # A raw snapshot-mosaic frame plus the central wavelength of each filter.
                key = "mosaic_image"
                tile = _tile_for(small.get("central_wavelengths"))
            else:
                key = pick_cube_key(shapes, dataset)
            ds = f[key]
            arr = ds[()]
            embedded = metadata_from_value(f[METADATA_KEY][()]) if METADATA_KEY in f else {}
            wl = pick_wavelengths({k: v for k, v in small.items() if k != key})
            if wl is None:
                for attr in WAVELENGTH_KEYS:
                    if attr in ds.attrs:
                        wl = np.asarray(ds.attrs[attr], dtype=float).ravel()
                        break
        return RawArray(arr, wl, meta={**embedded, "dataset": key}, mosaic_tile=tile)


def _tile_for(wavelengths: np.ndarray | None, default: int = 4) -> int:
    """Macropixel size from the number of filters (16 → 4×4, 25 → 5×5, …)."""
    n = 0 if wavelengths is None else int(np.size(wavelengths))
    t = round(n**0.5)
    return t if t >= 2 and t * t == n else default


register_reader(HDF5Reader())
