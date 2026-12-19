"""Aurum - gold valuation, market and outlook API.

Run from the project root:  uvicorn app.main:app --reload     (docs at /docs)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import numpy as np
import pandas as pd

import forecast as fc
import market
from build_data import DATA, KARAT_FINE, OZ_G
from gold_core import BUYBACK, CONDS, CRAFTS, FORMS, KARAT_FINE, Appraiser

WEB = Path(__file__).resolve().parent.parent / "public"
app = FastAPI(title="Aurum - Gold Valuation & Outlook", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

appraiser = Appraiser()
SERIES = market.load_series()
PRICES = SERIES["price"].to_numpy(float)
OVERVIEW = market.overview(SERIES)
BACKTEST = fc.backtest(PRICES)
DAILY = pd.read_csv(DATA / "gold_daily.csv")  # recent daily readings: date,price,source
LATEST = float(DAILY["price"].iloc[-1])
LATEST_DATE = str(DAILY["date"].iloc[-1])
TOLA_G = 11.6638038

Scenario = Literal["base", "rate_cuts", "risk_off", "strong_usd", "custom"]


class Item(BaseModel):
    weight_g: float = Field(gt=0.1, le=10_000)
    karat: Literal[10, 14, 18, 21, 22, 24]
    form: Literal["bar", "coin", "chain", "bracelet", "necklace", "ring", "earrings"]
    craft: Literal["Machine-made", "Handmade", "Designer"] = "Machine-made"
    condition: Literal["New", "Good", "Worn"] = "New"
    hallmarked: bool = True
    asking_price: Optional[float] = Field(default=None, gt=0, le=100_000_000)
    spot: Optional[float] = Field(default=None, gt=100, le=50_000, description="USD per troy oz; defaults to latest")


class ForecastReq(Item):
    horizon_months: int = Field(default=12, ge=3, le=36)
    scenario: Scenario = "base"
    drift_delta: float = Field(default=0.0, ge=-40, le=60, description="Annual drift overlay, %")
    vol_mult: float = Field(default=1.0, ge=0.5, le=2.5)


class BatchReq(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=40)
    horizon_months: int = Field(default=12, ge=3, le=36)
    scenario: Scenario = "base"


def _spec(i: Item) -> dict:
    return i.model_dump(include={"weight_g", "karat", "form", "craft", "condition", "hallmarked"})


def _value(i: Item) -> dict:
    out = appraiser.appraise(_spec(i), i.spot or LATEST)
    out.update(verdict=None, diff_pct=None, asking_price=i.asking_price)
    if i.asking_price:
        out["diff_pct"] = round((i.asking_price / out["estimate"] - 1) * 100, 1)
        out["verdict"] = "good_deal" if i.asking_price < out["low"] else "overpriced" if i.asking_price > out["high"] else "fair"
    return out


def _overlay(scenario: str, drift: float = 0.0, vol: float = 1.0) -> tuple[float, float]:
    if scenario == "custom":
        return drift, vol
    s = fc.SCENARIOS[scenario]
    return s["drift"], s["vol"]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metadata")
def metadata():
    return {
        "forms": FORMS, "crafts": CRAFTS, "conditions": CONDS,
        "karats": [{"karat": k, "fineness": f} for k, f in KARAT_FINE.items()],
        "bullion_forms": ["bar", "coin"], "buyback": BUYBACK,
        "spot": LATEST, "as_of": LATEST_DATE,
        "scenarios": fc.SCENARIOS, "model": appraiser.metrics, "backtest": BACKTEST,
    }


@app.post("/predict")
def predict(item: Item):
    return _value(item)


@app.post("/forecast")
def forecast(req: ForecastReq):
    val = _value(req)
    spot0 = req.spot or LATEST
    d, v = _overlay(req.scenario, req.drift_delta, req.vol_mult)
    mc = fc.monte_carlo(PRICES, req.horizon_months, d, v)
    per_spot = val["estimate"] / spot0
    scale = lambda k, base: [round(m * base) for m in mc[k]]
    return {
        "valuation": val, "months": fc.future_dates(SERIES["date"].iloc[-1], req.horizon_months),
        "spot": {f"p{p}": scale(f"p{p}", spot0) for p in fc.PCTS},
        "item": {f"p{p}": scale(f"p{p}", val["estimate"]) for p in fc.PCTS},
        "stats": {k: mc[k] for k in ("prob_up", "vol_ann_pct", "end_change_pct", "signal")},
        "scenario": {"key": req.scenario, "drift": d, "vol": v}, "backtest": BACKTEST, "item_per_spot": round(per_spot, 4),
    }


HORIZONS = [("Tomorrow", "d", 1), ("3 days", "d", 3), ("1 week", "d", 7), ("1 month", "m", 1), ("3 months", "m", 3),
            ("6 months", "m", 6), ("12 months", "m", 12), ("2 years", "m", 24)]


@app.post("/predictor")
def predictor(req: ForecastReq):
    """Last-3-days comparison plus a price table from tomorrow to 2 years ahead."""
    base = req.spot or LATEST
    val = _value(req.model_copy(update={"spot": base}))
    per = val["estimate"] / base
    drift, vol = _overlay(req.scenario, req.drift_delta, req.vol_mult)
    mc = fc.monte_carlo(PRICES, 24, drift, vol)
    sig = mc["vol_ann_pct"] / 100
    start = pd.Timestamp(LATEST_DATE)
    rows = []
    for label, unit, n in HORIZONS:
        if unit == "d":
            mid = base * (1 + drift / 100 * n / 365)
            band = 1.2816 * sig * np.sqrt(n / 365)
            lo, med, hi = mid * (1 - band), mid, mid * (1 + band)
            date = start + pd.Timedelta(days=n)
        else:
            lo, med, hi = (base * mc[k][n - 1] for k in ("p10", "p50", "p90"))
            date = start + pd.DateOffset(months=n)
        rows.append({"label": label, "date": date.strftime("%Y-%m-%d"), "change_pct": round((med / base - 1) * 100, 1),
                     "spot": {"p10": round(lo), "p50": round(med), "p90": round(hi)},
                     "item": {"p10": round(lo * per), "p50": round(med * per), "p90": round(hi * per)}})
    days, prev = [], None
    for _, r in DAILY.tail(3).iterrows():
        p = float(r["price"])
        days.append({"date": r["date"], "spot": round(p, 2), "change": None if prev is None else round(p - prev, 2),
                     "change_pct": None if prev is None else round((p / prev - 1) * 100, 2), "piece_value": round(p * per),
                     "g24": round(p * KARAT_FINE[24] / OZ_G, 2), "g22": round(p * KARAT_FINE[22] / OZ_G, 2),
                     "g18": round(p * KARAT_FINE[18] / OZ_G, 2)})
        prev = p
    first, last = days[0], days[-1]
    px = [d["spot"] for d in days]
    summary = {"change": round(last["spot"] - first["spot"], 2), "change_pct": round((last["spot"] / first["spot"] - 1) * 100, 2),
               "high": max(px), "low": min(px), "avg": round(sum(px) / 3, 2), "piece_change": last["piece_value"] - first["piece_value"]}
    return {"base": round(base, 2), "as_of": LATEST_DATE, "valuation": val, "rows": rows, "last3": {"days": days, "summary": summary},
            "signal": mc["signal"], "scenario": req.scenario}


@app.get("/market/overview")
def market_overview():
    return {**OVERVIEW, "backtest": BACKTEST}


@app.post("/portfolio/batch")
def portfolio(req: BatchReq):
    d, v = _overlay(req.scenario)
    mc = fc.monte_carlo(PRICES, req.horizon_months, d, v, n=1500)
    p50, p10, p90 = mc["p50"][-1], mc["p10"][-1], mc["p90"][-1]
    rows, tot = [], dict(melt=0, fair=0, asking=0, asking_n=0, projected=0, low=0, high=0)
    counts = {"good_deal": 0, "fair": 0, "overpriced": 0, "no_asking": 0}
    for n, it in enumerate(req.items, 1):
        r = _value(it)
        rows.append({"index": n, **_spec(it), "melt": r["melt"], "estimate": r["estimate"], "asking_price": it.asking_price,
                     "verdict": r["verdict"], "projected": round(r["estimate"] * p50)})
        counts[r["verdict"] or "no_asking"] += 1
        tot["melt"] += r["melt"]; tot["fair"] += r["estimate"]; tot["projected"] += r["estimate"] * p50
        tot["low"] += r["estimate"] * p10; tot["high"] += r["estimate"] * p90
        if it.asking_price:
            tot["asking"] += it.asking_price; tot["asking_n"] += 1
    return {"items": rows, "counts": counts, "horizon_months": req.horizon_months,
            "totals": {k: round(x) for k, x in tot.items()}, "end_change_pct": mc["end_change_pct"], "prob_up": mc["prob_up"]}


# Locally FastAPI serves the UI. On Vercel, public/ is served by the CDN and is not bundled
# with the function, so mounting it there would crash the app at import time.
if not os.environ.get("VERCEL") and (WEB / "index.html").exists():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
