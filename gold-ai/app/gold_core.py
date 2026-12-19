"""Gold valuation: melt value (exact) x learned dealer premium (gradient boosting)."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import r2_score

from build_data import DATA, OZ_G, KARAT_FINE, CRAFT_M, COND_M, FORM_P, build_listings, build_spot

TOLA_G = 11.6638038
FORMS, CRAFTS, CONDS = list(FORM_P), list(CRAFT_M), list(COND_M)
BUYBACK = {"bar": 0.985, "coin": 0.975}  # dealer buy-back as share of melt; jewellery default below
BUYBACK_JEWEL = 0.92
HERE = Path(__file__).resolve().parent
MODEL_PATH = HERE / "model.joblib"
REF = {"form": "chain", "craft": "Machine-made", "condition": "New", "hallmarked": True, "weight_g": 25.0}


def encode(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "form": df["form"].map(FORMS.index).astype(int),
        "craft": df["craft"].map(CRAFTS.index).astype(int),
        "cond": df["condition"].map(CONDS.index).astype(int),
        "hall": df["hallmarked"].astype(int),
        "karat": df["karat"].astype(float),
        "lw": np.log(df["weight_g"].astype(float)),
    })


def _new_model():
    return HistGradientBoostingRegressor(max_iter=350, learning_rate=0.07, max_leaf_nodes=24,
                                         categorical_features=[0], random_state=7)


def train() -> dict:
    """Fit premium model on data/listings.csv, calibrate an 80% range, save model + metrics."""
    path = DATA / "listings.csv"
    df = pd.read_csv(path) if path.exists() else build_listings()
    df = df.sample(frac=1, random_state=3).reset_index(drop=True)
    y = np.log(df["price_usd"] / df["melt_usd"]).to_numpy()
    X = encode(df)
    n = len(df)
    a, b = int(n * 0.7), int(n * 0.85)
    m = _new_model().fit(X[:a], y[:a])
    q = float(np.quantile(np.abs(y[a:b] - m.predict(X[a:b])), 0.80))
    pt = m.predict(X[b:])
    err = np.abs(np.exp(pt) - np.exp(y[b:]))
    metrics = {
        "n_listings": n,
        "test_r2_ratio": round(float(r2_score(y[b:], pt)), 4),
        "median_error_pct": round(float(np.median(np.abs(np.exp(pt - y[b:]) - 1)) * 100), 2),
        "mean_premium_error_pts": round(float(err.mean() * 100), 2),
        "range_covers": round(float(np.mean(np.abs(y[b:] - pt) <= q)), 3),
        "range_half_width_pct": round(float((np.exp(q) - 1) * 100), 1),
    }
    art = {"model": m, "q": q, "metrics": metrics}
    try:  # read-only hosts (e.g. Vercel) cannot save; the in-memory model is still used
        joblib.dump(art, MODEL_PATH, compress=3)
        (HERE / "metrics.json").write_text(json.dumps(metrics, indent=2))
    except OSError:
        pass
    return art


def load_artifact() -> dict:
    try:
        return joblib.load(MODEL_PATH)
    except Exception:  # missing file or scikit-learn version mismatch -> retrain (takes seconds)
        return train()


class Appraiser:
    def __init__(self):
        art = load_artifact()
        self.model, self.q, self.metrics = art["model"], art["q"], art["metrics"]

    def _ratios(self, rows: list[dict]) -> np.ndarray:
        return np.exp(self.model.predict(encode(pd.DataFrame(rows))))

    @staticmethod
    def melt(weight_g: float, karat: int, spot: float) -> float:
        return weight_g * KARAT_FINE[karat] * spot / OZ_G

    def appraise(self, spec: dict, spot: float) -> dict:
        spec = dict(spec)
        if spec["form"] in ("bar", "coin"):
            spec["craft"] = "Machine-made"
        melt = self.melt(spec["weight_g"], spec["karat"], spot)

        # counterfactuals: each factor swapped to a plain reference, others held fixed
        cf = [spec] + [{**spec, k: v} for k, v in REF.items()]
        r = self._ratios(cf)
        labels = {"form": "Form", "craft": "Craftsmanship", "condition": "Condition", "hallmarked": "Hallmark", "weight_g": "Size"}
        shown = {"form": spec["form"].title(), "craft": spec["craft"], "condition": spec["condition"],
                 "hallmarked": "Stamped" if spec["hallmarked"] else "Unstamped", "weight_g": f'{spec["weight_g"]:g} g'}
        attrib = []
        for i, k in enumerate(REF, start=1):
            if spec["form"] in ("bar", "coin") and k == "craft":
                continue
            attrib.append({"factor": labels[k], "value": shown[k], "delta_usd": round(melt * (r[0] - r[i]))})

        # weight x karat sensitivity
        ws = [round(spec["weight_g"] * f, 2) for f in (0.5, 0.75, 1, 1.5, 2)]
        ks = [14, 18, 22, 24]
        grid = [{**spec, "weight_g": w, "karat": k} for w in ws for k in ks]
        gr = self._ratios(grid)
        prices = [[round(self.melt(w, k, spot) * gr[i * len(ks) + j]) for j, k in enumerate(ks)] for i, w in enumerate(ws)]

        ratio = float(r[0])
        est = melt * ratio
        lo, hi = est * np.exp(-self.q), est * np.exp(self.q)
        buy = melt * BUYBACK.get(spec["form"], BUYBACK_JEWEL)
        return {
            "spot": round(spot, 2), "fineness": KARAT_FINE[spec["karat"]], "karat": spec["karat"], "weight_g": spec["weight_g"],
            "melt": round(melt), "estimate": round(est), "low": round(lo), "high": round(hi), "buyback": round(buy),
            "ratio": round(ratio, 4), "premium_pct": round((ratio - 1) * 100, 1), "per_gram": round(est / spec["weight_g"], 2),
            "attributions": attrib, "sensitivity": {"weights": ws, "karats": ks, "prices": prices},
        }
