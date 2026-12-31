"""Spatial/spectral classification for public algorithms.

``spatial`` means the algorithm uses or changes the x/y dimensions independently of the band
axis; ``spectral`` means it uses or changes the band axis; ``both`` means it genuinely combines
the two (for example, spatial sampling followed by a spectral transform).  Pointwise operations
are classified by the axis of the values/statistics they use, not by the shape of their output.

The preprocessing entries are read from the step registry so a newly registered step cannot
silently disappear from the catalog.  Compute and I/O entries are explicit because their public
functions do not all belong to one registry.
"""

from __future__ import annotations

from typing import Any

COMPUTE_DOMAINS: dict[str, str] = {
    # Analyzer statistics, quality and products.
    "compute.band_stats": "spatial",
    "compute.global_range": "both",
    "compute.mean_spectrum": "both",
    "compute.quality": "both",
    "compute.correlation": "spectral",
    "compute.stripe_profiles": "spatial",
    "compute.pca": "spectral",
    "compute.project": "spectral",
    "compute.rx": "spectral",
    "compute.pca_residual": "spectral",
    "compute.spectral_angle": "spectral",
    "compute.spectral_gradient": "spectral",
    "compute.summary_map": "spectral",
    "compute.region_stats": "spatial",
    "compute.line_profile": "both",
    "compute.scatter_points": "both",
    "compute.volume": "both",
    "compute.thumbnails": "both",
    "compute.clusters": "spectral",
    "compute.band_math": "both",
    # Image operations exposed to band math.
    "compute.imageops.stretch": "spatial",
    "compute.imageops.quantize": "spatial",
    "compute.imageops.equalize": "spatial",
    "compute.imageops.otsu": "spatial",
    "compute.imageops.subsample": "spatial",
    "compute.imageops.box": "spatial",
    "compute.imageops.gauss": "spatial",
    "compute.imageops.median": "spatial",
    "compute.imageops.dx": "spatial",
    "compute.imageops.dy": "spatial",
    "compute.imageops.grad": "spatial",
    "compute.imageops.laplace": "spatial",
    "compute.imageops.fft": "spatial",
    "compute.imageops.lowpass": "spatial",
    "compute.imageops.highpass": "spatial",
    "compute.imageops.erode": "spatial",
    "compute.imageops.dilate": "spatial",
    "compute.imageops.opening": "spatial",
    "compute.imageops.closing": "spatial",
    "compute.imageops.components": "spatial",
    "compute.imageops.area": "spatial",
    "compute.imageops.harris": "spatial",
    "compute.imageops.kmeans": "spectral",
    "compute.imageops.nearest": "spectral",
    # Capture simulations and geometry.
    "compute.capture.expose": "spatial",
    "compute.capture.defocus": "spatial",
    "compute.capture.bayer": "spatial",
    "compute.capture.debayer": "spatial",
    "compute.capture.demosaic": "spatial",
    "compute.capture.mosaic_frame": "both",
    "compute.capture.scan": "spatial",
    "compute.regions.region_mask": "spatial",
    "compute.bandmath.safe_eval": "both",
    # Snapshot-mosaic interchange.
    "io.demosaic.block": "both",
    "io.demosaic.bilinear": "both",
    "io.demosaic.mosaic": "both",
    # Spectral preservation metrics.
    "metrics.spectral_rmse": "spectral",
    "metrics.spectral_mae": "spectral",
    "metrics.spectral_correlation": "spectral",
    "metrics.spectral_angle": "spectral",
    "metrics.spectral_preservation": "spectral",
    "metrics.spectral_preservation_metrics": "spectral",
    "metrics.cube_spectral_preservation": "spectral",
    "metrics.invalid_fraction": "both",
    "metrics.registration_error": "spatial",
    "metrics.detection_scores": "both",
    "metrics.stripe_energy": "spatial",
}


def algorithm_domains() -> dict[str, str]:
    """Return ``algorithm name -> domain`` for preprocessing, compute, I/O and metrics."""
    from spektrify.preprocess import step_schema

    result = {f"preprocess.{s['name']}": s["domain"] for s in step_schema()}
    result.update(COMPUTE_DOMAINS)
    return result


def algorithm_domain(name: str) -> str:
    """Look up one catalog entry, accepting either a full or bare public name."""
    domains = algorithm_domains()
    if name in domains:
        return domains[name]
    matches = [domain for key, domain in domains.items() if key.rsplit(".", 1)[-1] == name]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise KeyError(f"unknown algorithm {name!r}")
    raise KeyError(f"ambiguous algorithm name {name!r}; use its full catalog key")


def algorithm_catalog() -> list[dict[str, Any]]:
    """JSON-able catalog rows, useful for documentation and API clients."""
    return [
        {"name": name, "domain": domain} for name, domain in sorted(algorithm_domains().items())
    ]


__all__ = ["COMPUTE_DOMAINS", "algorithm_catalog", "algorithm_domain", "algorithm_domains"]
