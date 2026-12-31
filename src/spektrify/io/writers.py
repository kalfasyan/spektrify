"""Saving cubes and raw mosaics. Files are written as ``(H, W, C)`` plus wavelengths, the
layout the readers in this package (and most other tools) pick up without options.

Processed cubes also carry a versioned ``spektrify_metadata`` JSON dataset.  It contains the
structured preprocessing records and losslessly encoded parameters, so an output file is a
self-contained record of how its values were produced.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from spektrify._metadata import METADATA_KEY, encode_metadata
from spektrify.model import Cube

CUBE_SUFFIXES = (".npz", ".h5", ".hdf5")


def save_cube(cube: Cube, path: str | Path) -> Path:
    """Write ``cube`` to ``.npz`` or ``.h5`` with data, wavelengths and provenance metadata."""
    path = Path(path)
    hwc = cube.data.transpose(1, 2, 0)
    metadata = encode_metadata(cube.json_meta())
    arrays = (
        {"cube": hwc}
        if cube.wavelengths is None
        else {"cube": hwc, "wavelengths": cube.wavelengths}
    )
    suffix = path.suffix.lower()
    if suffix == ".npz":
        np.savez_compressed(path, **arrays, **{METADATA_KEY: np.asarray(metadata)})  # ty: ignore[invalid-argument-type]
    elif suffix in (".h5", ".hdf5"):
        import h5py

        with h5py.File(path, "w") as f:
            for name, arr in arrays.items():
                f.create_dataset(name, data=arr, compression="gzip", compression_opts=4)
            f["cube"].attrs["layout"] = "hwc"
            f.create_dataset(METADATA_KEY, data=metadata)
    else:
        raise ValueError(f"can't write {suffix!r}; use one of {CUBE_SUFFIXES}")
    return path


def save_raw_mosaic(mosaic: np.ndarray, wavelengths: np.ndarray, path: str | Path) -> Path:
    """Write a 2-D sensor frame as HDF5 (``mosaic_image`` + ``central_wavelengths``).

    :func:`spektrify.io.load_cube` demosaics this representation on open.
    """
    import h5py

    path = Path(path)
    with h5py.File(path, "w") as f:
        f.create_dataset("mosaic_image", data=mosaic, compression="gzip", compression_opts=4)
        f["central_wavelengths"] = np.asarray(wavelengths, dtype=np.float64)
    return path
