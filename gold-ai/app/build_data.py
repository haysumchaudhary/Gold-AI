"""Generate runtime data: monthly gold spot series and dealer-style listings.

Spot series = approximate monthly averages (USD per troy oz). 2018-2025 follow the
public record; 2026 is anchored to the Jan-2026 record (~$5.6k) and the Dec-2026 level
(~$3.65k) with interpolated months. Replace data/gold_monthly.csv with your own feed
(date,price) any time - everything downstream reads it.

Listings = generated dealer-style market prices (melt value x premium + noise). Replace
data/listings.csv with real listings (same columns) and re-run train.py to learn real premiums.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
OZ_G = 31.1034768
KARAT_FINE = {10: 0.417, 14: 0.585, 18: 0.750, 21: 0.875, 22: 0.916, 24: 0.999}
FORM_P = {"bar": 0.025, "coin": 0.045, "chain": 0.12, "bracelet": 0.20, "necklace": 0.24, "ring": 0.30, "earrings": 0.34}
CRAFT_M = {"Machine-made": 1.0, "Handmade": 1.6, "Designer": 2.8}
COND_M = {"New": 1.0, "Good": 0.75, "Worn": 0.4}

ANCHORS = {
    2018: [1331, 1331, 1325, 1335, 1304, 1281, 1238, 1202, 1199, 1215, 1222, 1250],
    2019: [1291, 1319, 1302, 1286, 1284, 1358, 1414, 1500, 1511, 1495, 1470, 1481],
    2020: [1560, 1597, 1593, 1680, 1715, 1730, 1840, 1970, 1920, 1900, 1870, 1860],
    2021: [1865, 1810, 1730, 1760, 1850, 1810, 1800, 1790, 1760, 1780, 1820, 1800],
    2022: [1815, 1860, 1930, 1920, 1850, 1830, 1730, 1765, 1680, 1665, 1730, 1795],
    2023: [1920, 1870, 1930, 1990, 1980, 1940, 1960, 1920, 1920, 1930, 1990, 2030],
    2024: [2040, 2025, 2160, 2330, 2350, 2320, 2400, 2440, 2570, 2690, 2650, 2650],
    2025: [2800, 2900, 3000, 3200, 3300, 3350, 3340, 3400, 3650, 4000, 4050, 4300],
    2026: [5100, 5000, 4750, 4450, 4200, 4000, 3850, 3700, 3640, 3700, 3900, 3645],
}


def build_spot() -> pd.DataFrame:
    rows = [(f"{y}-{m + 1:02d}", p) for y, ps in ANCHORS.items() for m, p in enumerate(ps)]
    return pd.DataFrame(rows, columns=["date", "price"])


def premium(form, karat, weight, craft, cond, hall):
    """Generating rule for dealer premium over melt (ratio = 1 + premium)."""
    jewel = form not in ("bar", "coin")
    a, s = (0.22, 12.0) if jewel else ((0.10, 15.0) if form == "bar" else (0.06, 15.0))
    p = FORM_P[form] + a * np.exp(-weight / s)
    if jewel:
        p *= CRAFT_M[craft] * (24 / karat) ** 0.9
    p *= COND_M[cond]
    ratio = 1 + p - (0.03 if cond == "Worn" else 0.0)
    if not hall:
        ratio *= 0.93 if jewel else 0.90
    return ratio


def build_listings(n: int = 4000, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    spot = build_spot().set_index("date")["price"]
    rows = []
    for _ in range(n):
        form = rng.choice(list(FORM_P), p=[0.14, 0.12, 0.16, 0.12, 0.12, 0.2, 0.14])
        if form in ("bar", "coin"):
            karat = int(rng.choice([24, 22, 21], p=[0.8, 0.15, 0.05]))
            weight = float(np.round(rng.choice([1, 2.5, 5, 10, 20, 31.1, 50, 100, 250, 1000]), 1))
            craft, cond = "Machine-made", rng.choice(["New", "Good"], p=[0.85, 0.15])
        else:
            karat = int(rng.choice([10, 14, 18, 21, 22, 24], p=[0.04, 0.16, 0.3, 0.1, 0.34, 0.06]))
            weight = float(np.round(np.exp(rng.normal(2.2, 0.85)).clip(0.8, 250), 1))
            craft = rng.choice(list(CRAFT_M), p=[0.55, 0.3, 0.15])
            cond = rng.choice(list(COND_M), p=[0.45, 0.4, 0.15])
        hall = bool(rng.random() < 0.88)
        date = rng.choice(list(spot.index[-24:]))
        melt = weight * KARAT_FINE[karat] * spot[date] / OZ_G
        ratio = premium(form, karat, weight, craft, cond, hall) * np.exp(rng.normal(0, 0.06))
        rows.append((date, form, karat, weight, craft, cond, hall, round(spot[date], 2), round(melt, 2), round(melt * ratio, 2)))
    cols = ["date", "form", "karat", "weight_g", "craft", "condition", "hallmarked", "spot_usd_oz", "melt_usd", "price_usd"]
    return pd.DataFrame(rows, columns=cols)


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    build_spot().to_csv(DATA / "gold_monthly.csv", index=False)
    build_listings().to_csv(DATA / "listings.csv", index=False)
    print("wrote data/gold_monthly.csv and data/listings.csv")
