"""Monthly gold forecast: damped Holt + Ridge AR + shrunk drift -> Monte Carlo fan, plus walk-forward backtest."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

SCENARIOS = {
    "base": {"label": "Base", "drift": 0.0, "vol": 1.0, "note": "Model path, no overlay"},
    "rate_cuts": {"label": "Rate cuts", "drift": 12.0, "vol": 1.0, "note": "Falling real yields lift gold"},
    "risk_off": {"label": "Risk-off", "drift": 20.0, "vol": 1.35, "note": "Safe-haven bid, wider swings"},
    "strong_usd": {"label": "Strong dollar", "drift": -12.0, "vol": 1.1, "note": "A firm dollar weighs on gold"},
}
PCTS = (10, 25, 50, 75, 90)


def _holt(y: np.ndarray, h: int, a=0.5, b=0.12, phi=0.85) -> np.ndarray:
    level, trend = y[0], y[1] - y[0]
    for v in y[1:]:
        prev = level
        level = a * v + (1 - a) * (prev + phi * trend)
        trend = b * (level - prev) + (1 - b) * phi * trend
    return level + np.cumsum([phi ** k for k in range(1, h + 1)]) * trend - y[-1]


def _ar(r: np.ndarray, h: int, lags=3) -> np.ndarray:
    r = r[-96:]
    X = np.column_stack([r[i:len(r) - lags + i] for i in range(lags)])
    m = Ridge(alpha=0.01).fit(X, r[lags:])
    hist, out = list(r[-lags:]), []
    for _ in range(h):
        out.append(float(m.predict([hist[-lags:]])[0]))
        hist.append(out[-1])
    return np.cumsum(out)


def ensemble_path(prices: np.ndarray, h: int) -> np.ndarray:
    """Expected cumulative log-return for months 1..h."""
    y = np.log(prices)
    r = np.diff(y)
    drift = np.cumsum(np.full(h, r[-12:].mean() * 0.5))
    return (_holt(y[-60:], h) + _ar(r, h) + drift) / 3


def monte_carlo(prices, h, drift_pct=0.0, vol_mult=1.0, n=3000, seed=7) -> dict:
    prices = np.asarray(prices, float)
    r = np.diff(np.log(prices))
    ew = np.sqrt(np.average(r[-24:] ** 2, weights=0.94 ** np.arange(23, -1, -1)))
    sigma = (0.6 * ew + 0.4 * r.std()) * vol_mult
    cum = ensemble_path(prices, h)
    step = np.diff(np.concatenate([[0], cum])) + np.log1p(drift_pct / 100) / 12
    rng = np.random.default_rng(seed)
    eps = rng.standard_t(5, (n, h)) / np.sqrt(5 / 3)
    paths = np.cumsum(step + sigma * eps, axis=1)
    mult = np.exp(paths)
    out = {f"p{p}": np.round(np.percentile(mult, p, axis=0), 4).tolist() for p in PCTS}
    end = mult[:, -1]
    chg = (out["p50"][-1] - 1) * 100
    return {**out, "prob_up": round(float((end > 1).mean()), 3), "vol_ann_pct": round(sigma * np.sqrt(12) * 100, 1),
            "end_change_pct": round(chg, 1), "signal": "Tailwind" if chg > 3 else "Headwind" if chg < -3 else "Sideways"}


def future_dates(last: str, h: int) -> list[str]:
    return [str(p) for p in pd.period_range(pd.Period(last, "M") + 1, periods=h, freq="M")]


def backtest(prices, horizon=3, n_origins=24) -> dict:
    p = np.asarray(prices, float)
    rows = []
    for i in range(len(p) - horizon - n_origins, len(p) - horizon):
        cum = ensemble_path(p[: i + 1], horizon)[-1]
        rows.append((p[i], p[i] * np.exp(cum), p[i + horizon]))
    base, pred, act = map(np.array, zip(*rows))
    mape = float(np.mean(np.abs(pred / act - 1)) * 100)
    naive = float(np.mean(np.abs(base / act - 1)) * 100)
    direction = float(np.mean(np.sign(pred - base) == np.sign(act - base)) * 100)
    return {"horizon": horizon, "origins": len(rows), "mape_pct": round(mape, 2), "naive_mape_pct": round(naive, 2),
            "directional_pct": round(direction, 1), "predicted": np.round(pred).tolist(), "actual": np.round(act).tolist()}
