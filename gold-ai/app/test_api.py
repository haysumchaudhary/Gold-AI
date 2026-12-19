from fastapi.testclient import TestClient

from main import app

c = TestClient(app)
RING = dict(weight_g=10, karat=22, form="ring", craft="Machine-made", condition="New", hallmarked=True)


def test_health_and_metadata():
    assert c.get("/health").json() == {"status": "ok"}
    m = c.get("/metadata").json()
    assert "ring" in m["forms"] and m["spot"] > 100 and m["model"]["range_covers"] > 0.7


def test_predict_sane():
    r = c.post("/predict", json=RING).json()
    assert r["low"] < r["estimate"] < r["high"]
    assert r["estimate"] > r["melt"] > r["buyback"]
    assert abs(r["melt"] - 10 * 0.916 * r["spot"] / 31.1034768) < 1


def test_monotonic_in_weight_and_karat():
    a = c.post("/predict", json=RING).json()["estimate"]
    assert c.post("/predict", json={**RING, "weight_g": 20}).json()["estimate"] > a
    assert c.post("/predict", json={**RING, "karat": 14}).json()["estimate"] < a


def test_premium_ordering():
    bar = c.post("/predict", json={**RING, "form": "bar", "karat": 24}).json()["premium_pct"]
    ring = c.post("/predict", json=RING).json()["premium_pct"]
    designer = c.post("/predict", json={**RING, "craft": "Designer"}).json()["premium_pct"]
    assert bar < ring < designer


def test_verdicts():
    est = c.post("/predict", json=RING).json()["estimate"]
    assert c.post("/predict", json={**RING, "asking_price": est * 0.5}).json()["verdict"] == "good_deal"
    assert c.post("/predict", json={**RING, "asking_price": est * 2}).json()["verdict"] == "overpriced"
    assert c.post("/predict", json={**RING, "asking_price": est}).json()["verdict"] == "fair"


def test_forecast_shapes():
    r = c.post("/forecast", json={**RING, "horizon_months": 9, "scenario": "risk_off"}).json()
    assert len(r["months"]) == len(r["item"]["p50"]) == 9
    assert all(a <= b <= d for a, b, d in zip(r["item"]["p10"], r["item"]["p50"], r["item"]["p90"]))
    assert r["stats"]["signal"] in ("Tailwind", "Headwind", "Sideways")


def test_market_and_batch():
    o = c.get("/market/overview").json()
    assert len(o["series"]["dates"]) == len(o["series"]["price"]) and len(o["karats"]) == 6
    b = c.post("/portfolio/batch", json={"items": [RING, {**RING, "form": "bar", "karat": 24, "weight_g": 100}]}).json()
    assert b["totals"]["fair"] > b["totals"]["melt"] and len(b["items"]) == 2


def test_validation():
    assert c.post("/predict", json={**RING, "karat": 19}).status_code == 422
    assert c.post("/predict", json={**RING, "weight_g": -1}).status_code == 422


def test_predictor_and_last3():
    r = c.post("/predictor", json={**RING, "scenario": "base"}).json()
    assert len(r["rows"]) == 8 and len(r["last3"]["days"]) == 3
    assert all(x["item"]["p10"] <= x["item"]["p50"] <= x["item"]["p90"] for x in r["rows"])
    assert r["rows"][0]["spot"]["p90"] - r["rows"][0]["spot"]["p10"] < r["rows"][-1]["spot"]["p90"] - r["rows"][-1]["spot"]["p10"]
    assert r["last3"]["days"][0]["change"] is None and r["last3"]["summary"]["high"] >= r["last3"]["summary"]["low"]
