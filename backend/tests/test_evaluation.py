import pytest

from app.services.evaluation import correlation, mean_absolute_error


def test_evaluation_metrics_measure_error_and_rank_agreement():
    labels = [0.0, 0.5, 1.0]

    assert mean_absolute_error([0.1, 0.4, 0.8], labels) == pytest.approx(2 / 15)
    assert correlation(labels, labels) == pytest.approx(1.0)
    assert correlation([1.0, 0.5, 0.0], labels) == pytest.approx(-1.0)


def test_evaluation_metrics_handle_insufficient_or_constant_data():
    assert correlation([0.5, 0.5], [0.0, 1.0]) is None
    assert correlation([1.0], [1.0]) is None
    with pytest.raises(ValueError, match="same non-zero length"):
        mean_absolute_error([], [])
