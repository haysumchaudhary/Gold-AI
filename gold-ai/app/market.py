"""Spot history, snapshot stats and per-karat price table."""
from __future__ import annotations

import numpy as np
import pandas as pd

from build_data import DATA, KARAT_FINE, OZ_G, build_spot

TOLA_G = 11.6638038


def load_series() -> pd.DataFrame:
    path = DATA / "gold_monthly.csv"
    df = pd.read_csv(path) if path.exists() else build_spot()
    return df.sort_values("date").reset_index(drop=True)


def karat_table(spot: float) -> list[dict]:
    return [{"karat": k, "fineness": f, "gram": round(spot * f / OZ_G, 2), "tola": round(spot * f / OZ_G * TOLA_G),
             "oz": round(spot * f)} for k, f in KARAT_FINE.items()]


def overview(df: pd.DataFrame) -> dict:
    p = df["price"].to_numpy(float)
    spot = p[-1]
    ret = np.diff(np.log(p))
    peak = np.maximum.accumulate(p)
    dd = (p / peak - 1) * 100
    vol = pd.Series(ret).rolling(12).std().to_numpy() * np.sqrt(12) * 100
    vol = np.concatenate([[np.nan], vol])
    last_dec = df[df["date"].str.endswith("-12")].iloc[-2]["price"] if (df["date"].str.endswith("-12")).sum() > 1 else p[0]
    ath_i = int(np.argmax(p))
    ch = lambda m: round((spot / p[-1 - m] - 1) * 100, 1)
    return {
        "snapshot": {"spot": round(spot, 2), "as_of": df["date"].iloc[-1], "chg_1m": ch(1), "chg_3m": ch(3), "chg_12m": ch(12),
                     "ytd": round((spot / last_dec - 1) * 100, 1), "ath": round(p[ath_i]), "ath_date": df["date"].iloc[ath_i],
                     "from_ath_pct": round(dd[-1], 1), "vol_12m_pct": round(float(np.nanstd(ret[-12:]) * np.sqrt(12) * 100), 1)},
        "series": {"dates": df["date"].tolist(), "price": np.round(p).tolist(), "drawdown": np.round(dd, 1).tolist(),
                   "vol": [None if np.isnan(v) else round(float(v), 1) for v in vol]},
        "karats": karat_table(spot),
    }
