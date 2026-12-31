"""NumPy ``.npy`` / ``.npz`` readers."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from spektrify._metadata import METADATA_KEY, metadata_from_value
from spektrify.io._common import pick_cube_key, pick_wavelengths, sidecar_wavelengths
from spektrify.io.base import RawArray, register_reader


class NpyReader:
    suffixes: tuple[str, ...] = (".npy",)

    def read(self, path: Path, *, dataset: str | None = None) -> RawArray:
        return RawArray(np.load(path, mmap_mode="r"), sidecar_wavelengths(path))


class NpzReader:
    suffixes: tuple[str, ...] = (".npz",)

    def read(self, path: Path, *, dataset: str | None = None) -> RawArray:
        with np.load(path) as z:
            items = {k: z[k] for k in z.files}
        key = pick_cube_key({k: v.shape for k, v in items.items()}, dataset)
        wl = pick_wavelengths({k: v for k, v in items.items() if k != key})
        embedded = metadata_from_value(items[METADATA_KEY]) if METADATA_KEY in items else {}
        return RawArray(items[key], wl, meta={**embedded, "dataset": key})


register_reader(NpyReader())
register_reader(NpzReader())
