"""PCA and RX numerical validation against independent NumPy calculations."""

from __future__ import annotations

import numpy as np

from spektrify.compute.numpy_backend import NumpyAnalyzer
from spektrify.model import Cube


def test_pca_matches_independent_covariance_eigendecomposition() -> None:
    rng = np.random.default_rng(42)
    samples = (
        rng.normal(size=(80, 4))
        @ np.array(
            [[1.0, 0.2, 0.0, 0.1], [0.0, 1.3, 0.2, 0.0], [0.1, 0.0, 0.8, 0.2], [0.0, 0.1, 0.0, 0.5]]
        ).T
    )
    cube = Cube(samples.T.reshape(4, 1, 80).astype(np.float32))
    analyzer = NumpyAnalyzer(cube)
    result = analyzer.pca(2)
    covariance = np.cov(analyzer.samples, rowvar=False)
    eigenvalues = np.linalg.eigvalsh(covariance)[::-1]
    np.testing.assert_allclose(result["eigenvalues"], eigenvalues[:2], rtol=1e-5, atol=1e-5)
    np.testing.assert_allclose(
        result["explained"], eigenvalues[:2] / eigenvalues.sum(), rtol=1e-5, atol=1e-5
    )
    assert result["n_samples"] == analyzer.samples.shape[0]


def test_pca_complete_case_sampling_and_degenerate_covariance() -> None:
    rng = np.random.default_rng(7)
    data = rng.normal(size=(3, 4, 4)).astype(np.float32)
    data[0, 0, 0] = np.nan
    analyzer = NumpyAnalyzer(Cube(data))
    result = analyzer.pca(2)
    assert result["n_samples"] == 15
    assert np.isnan(analyzer.project(2)[:, 0, 0]).all()

    for constant in (
        Cube(np.ones((3, 2, 2), dtype=np.float32)),
        Cube(np.ones((3, 1, 1), dtype=np.float32)),
    ):
        degenerate = NumpyAnalyzer(constant).pca(2)
        assert np.isnan(degenerate["eigenvalues"]).all()
        assert np.isnan(degenerate["components"]).all()


def test_rx_matches_full_covariance_mahalanobis_and_handles_degeneracy() -> None:
    rng = np.random.default_rng(11)
    transform = np.array([[1.0, 0.2, 0.0], [0.1, 1.4, 0.2], [0.0, 0.1, 0.7]])
    samples = rng.normal(size=(100, 3)) @ transform.T
    analyzer = NumpyAnalyzer(Cube(samples.T.reshape(3, 1, 100).astype(np.float32)))
    centered = analyzer.samples - analyzer.samples.mean(axis=0)
    covariance = np.cov(analyzer.samples, rowvar=False)
    solved = np.linalg.solve(covariance, centered.T).T
    expected = np.sqrt(np.sum(centered * solved, axis=1))
    actual = analyzer.rx(k=3, regularization=1e-12)
    np.testing.assert_allclose(actual.ravel(), expected, rtol=2e-4, atol=2e-4)

    for constant in (
        Cube(np.ones((3, 2, 2), dtype=np.float32)),
        Cube(np.ones((3, 1, 1), dtype=np.float32)),
    ):
        assert np.isnan(NumpyAnalyzer(constant).rx()).all()

    x = np.linspace(-1.0, 1.0, 20, dtype=np.float32)
    rank_one = Cube(np.stack([x, 2 * x, 3 * x]).reshape(3, 1, 20))
    assert np.isfinite(NumpyAnalyzer(rank_one).rx(k=3)).all()
