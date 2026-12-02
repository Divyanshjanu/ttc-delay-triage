"""Remaining-time model: one gradient boosting model per quantile -> P10 / P50 / P90."""
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

CAT = ["route", "cause"]
NUM = ["elapsed", "hour", "dow", "temp_c", "precip_mm"]
FEATURES = CAT + NUM
QUANTILES = (0.1, 0.5, 0.9)


def _pipe(q):
    prep = ColumnTransformer(
        [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan), CAT)],
        remainder="passthrough")
    gb = HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=150, learning_rate=0.1,
                                       categorical_features=[0, 1], random_state=0)
    return Pipeline([("prep", prep), ("gb", gb)])


class RemainingTimeModel:
    def fit(self, rows: pd.DataFrame):
        self.models = {q: _pipe(q).fit(rows[FEATURES], rows["remaining"]) for q in QUANTILES}
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        P = np.column_stack([self.models[q].predict(rows[FEATURES]) for q in QUANTILES])
        P = np.clip(np.sort(P, axis=1), 0, None)  # keep P10 <= P50 <= P90 and never negative
        return pd.DataFrame(P, columns=["p10", "p50", "p90"], index=rows.index)

    def save(self, path):
        joblib.dump(self, path)

    @staticmethod
    def load(path):
        return joblib.load(path)


class MedianBaseline:
    """The simple rule we have to beat: median remaining minutes per cause x elapsed."""
    def fit(self, rows):
        self.by = rows.groupby(["cause", "elapsed"])["remaining"].median().rename("b").reset_index()
        self.fallback = rows.groupby("elapsed")["remaining"].median()
        return self

    def predict(self, rows):
        m = rows[["cause", "elapsed"]].merge(self.by, how="left", on=["cause", "elapsed"])
        m.index = rows.index
        return m["b"].fillna(rows["elapsed"].map(self.fallback))
