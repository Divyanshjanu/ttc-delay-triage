"""The three numbers from slide 6, plus the fairness check."""
import numpy as np
import pandas as pd
from sklearn.metrics import mean_pinball_loss


def interval_coverage(y, lo, hi) -> float:
    return float(((y >= lo) & (y <= hi)).mean())


def evaluate(rows: pd.DataFrame, pred: pd.DataFrame) -> dict:
    y = rows["remaining"]
    return {"pinball_10": mean_pinball_loss(y, pred.p10, alpha=0.1),
            "pinball_50": mean_pinball_loss(y, pred.p50, alpha=0.5),
            "pinball_90": mean_pinball_loss(y, pred.p90, alpha=0.9),
            "mae_p50": float((y - pred.p50).abs().mean()),
            "coverage_p10_p90": interval_coverage(y, pred.p10, pred.p90)}


def _top3(g, col):
    return set(g.nlargest(3, col).index)


def precision_at_3(df, pred_col, actual_col, window="30min") -> float:
    """In each time window with 3+ delays: how many of our top 3 are in the real top 3?"""
    d = df.reset_index(drop=True)
    d["w"] = d["start"].dt.floor(window)
    scores = [len(_top3(g, pred_col) & _top3(g, actual_col)) / 3 for _, g in d.groupby("w") if len(g) >= 3]
    return float(np.mean(scores)) if scores else float("nan")


def nia_share_top3(df, score_col, window="30min", equity_boost=1.0) -> float:
    """Share of top-3 spots that go to Neighbourhood Improvement Area delays.
    equity_boost > 1 = equity-weighted ranking (the multiplier is the TTC's call, 1.5 is just an example)."""
    d = df.reset_index(drop=True)
    d["w"] = d["start"].dt.floor(window)
    d["_s"] = d[score_col] * np.where(d["nia"], equity_boost, 1.0)
    picks = [d.loc[list(_top3(g, "_s")), "nia"] for _, g in d.groupby("w") if len(g) >= 3]
    return float(pd.concat(picks).mean()) if picks else float("nan")
