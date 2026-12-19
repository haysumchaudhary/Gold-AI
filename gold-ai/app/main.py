"""Aurum - gold valuation, market and outlook API.

Run from the project root:  uvicorn app.main:app --reload     (docs at /docs)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import forecast as fc
import market
from gold_core import BUYBACK, CONDS, CRAFTS, FORMS, KARAT_FINE, Appraiser

WEB = Path(__file__).resolve().parent.parent / "public"
app = FastAPI(title="Aurum - Gold Valuation & Outlook", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

appraiser = Appraiser()
SERIES = market.load_series()
PRICES = SERIES["price"].to_numpy(float)
OVERVIEW = market.overview(SERIES)
BACKTEST = fc.backtest(PRICES)
LATEST = float(PRICES[-1])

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
        "spot": LATEST, "as_of": OVERVIEW["snapshot"]["as_of"],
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


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
