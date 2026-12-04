import pytest

from metrics import Confusion, brier_score, calibration_bins, log_loss, wilson_interval


def test_confusion_metrics():
    c = Confusion()
    for predicted, actual in [(True, True)] * 8 + [(True, False)] * 2 + [(False, True)] * 4 + [(False, False)] * 86:
        c.add(predicted, actual)
    assert c.precision == pytest.approx(0.8)
    assert c.recall == pytest.approx(8 / 12)
    low, high = c.report()["precision_95ci"]
    assert low < 0.8 < high


def test_wilson_handles_extremes():
    assert wilson_interval(0, 0) == (0.0, 1.0)
    low, high = wilson_interval(10, 10)
    assert high == pytest.approx(1.0) and low > 0.6


def test_probability_scores():
    assert brier_score([0.5, 0.5], [1, 0]) == pytest.approx(0.25)
    assert log_loss([0.9], [1]) < log_loss([0.6], [1])
    assert calibration_bins([0.1, 0.15, 0.9], [0, 0, 1], bins=5)[0]["n"] == 2