"""Evaluation metrics with honest uncertainty. Small samples get wide intervals; report them."""
import math
from dataclasses import dataclass


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion. Better than p +/- 1.96*sqrt(p(1-p)/n) for small n."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


@dataclass
class Confusion:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0

    def add(self, predicted: bool, actual: bool) -> None:
        if predicted and actual:
            self.tp += 1
        elif predicted and not actual:
            self.fp += 1
        elif not predicted and actual:
            self.fn += 1
        else:
            self.tn += 1

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else float("nan")

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else float("nan")

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else float("nan")

    def report(self) -> dict:
        return {
            "n": self.tp + self.fp + self.fn + self.tn,
            "tp": self.tp, "fp": self.fp, "fn": self.fn, "tn": self.tn,
            "precision": self.precision,
            "precision_95ci": wilson_interval(self.tp, self.tp + self.fp),
            "recall": self.recall,
            "recall_95ci": wilson_interval(self.tp, self.tp + self.fn),
            "f1": self.f1,
        }


def brier_score(predictions: list[float], outcomes: list[int]) -> float:
    """Mean squared error of probabilities. 0 is perfect; always predicting 0.5 scores 0.25."""
    return sum((p - y) ** 2 for p, y in zip(predictions, outcomes)) / len(predictions)


def log_loss(predictions: list[float], outcomes: list[int], eps: float = 1e-6) -> float:
    total = 0.0
    for p, y in zip(predictions, outcomes):
        p = min(max(p, eps), 1 - eps)
        total += -(y * math.log(p) + (1 - y) * math.log(1 - p))
    return total / len(predictions)


def calibration_bins(predictions: list[float], outcomes: list[int], bins: int = 5) -> list[dict]:
    """Groups predictions into equal-width bins and compares mean prediction with observed rate."""
    rows = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(predictions) if lo <= p < hi or (b == bins - 1 and p == 1.0)]
        if not idx:
            continue
        mean_p = sum(predictions[i] for i in idx) / len(idx)
        observed = sum(outcomes[i] for i in idx) / len(idx)
        rows.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(idx), "mean_predicted": mean_p, "observed": observed})
    return rows