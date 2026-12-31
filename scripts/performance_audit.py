#!/usr/bin/env python3
"""Measure deterministic preprocessing/PCA/RX time and Python allocation peaks.

Run from the repository root with ``python scripts/performance_audit.py``.  The report is
informational hardware-specific evidence, not a performance acceptance threshold.
"""

from __future__ import annotations

import argparse
import gc
import json
import time
import tracemalloc
from pathlib import Path
from typing import Any

import numpy as np

from spektrify.compute import create_analyzer
from spektrify.model import Cube
from spektrify.preprocess import Pipeline

SHAPES = ((32, 64, 64), (64, 128, 128), (96, 192, 256))


def make_cube(shape: tuple[int, int, int], seed: int = 0) -> Cube:
    rng = np.random.default_rng(seed)
    data = rng.normal(size=shape).astype(np.float32)
    return Cube(data, np.linspace(400.0, 700.0, shape[0]))


def run() -> dict[str, Any]:
    results = []
    for shape in SHAPES:
        cube = make_cube(shape)
        operations = (
            ("bin2", lambda cube=cube: Pipeline.parse(["bin:2"]).apply(cube)),
            ("pca5", lambda cube=cube: create_analyzer(cube).pca(5)),
            ("rx5", lambda cube=cube: create_analyzer(cube).rx(5)),
        )
        for name, operation in operations:
            gc.collect()
            tracemalloc.start()
            started = time.perf_counter()
            error = None
            try:
                operation()
            except Exception as e:  # report a failed operation rather than hiding it
                error = f"{type(e).__name__}: {e}"
            elapsed = time.perf_counter() - started
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            results.append(
                {
                    "shape_chw": list(shape),
                    "operation": name,
                    "seconds": elapsed,
                    "peak_python_bytes": peak,
                    "error": error,
                }
            )
    return {"schema_version": 1, "seed": 0, "tracemalloc": True, "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run()
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
