# Aurum: gold valuation and outlook

Appraise a piece of gold, check an asking price, see where the market is, and view a
probabilistic price outlook. FastAPI + scikit-learn backend, vanilla JS / SVG frontend.

**How the value is built:** `melt value x dealer premium`.
Melt is exact (weight x fineness x spot). The premium (form, craftsmanship, condition,
hallmark, size, purity) comes from a gradient-boosting model with a calibrated 80% range.
Weights show in grams, tola or troy ounces.

## Run

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload                         # http://localhost:8000  (API docs at /docs)
```
The model trains itself on first start if `app/model.joblib` is missing or was saved by another
scikit-learn version.

## Tests
```bash
pip install -r requirements-dev.txt
cd app && python -m pytest test_api.py -q
```

## Structure
```
app/main.py          API: /predict /forecast /market/overview /portfolio/batch /metadata
app/gold_core.py     premium model, melt value, factor attribution, sensitivity grid
app/forecast.py      damped Holt + Ridge AR + drift -> Monte Carlo fan, walk-forward backtest
app/market.py        history, drawdown, volatility, per-karat prices
app/train.py         retrains the premium model
app/build_data.py    generates data/gold_monthly.csv and data/listings.csv
public/              the interface (index.html, styles.css, app.js)
```

## Data you should know about
- `data/gold_monthly.csv` holds approximate monthly average prices. 2026 months between the
  January record and December are interpolated. Replace it with a real feed (`date,price`).
- `data/listings.csv` is **generated** dealer-style data (melt x premium + noise). The premium
  model therefore reflects typical dealer ranges, not your local market. Replace it with real
  listings (same columns) and run `cd app && python train.py`.
- Gold is close to a random walk. The backtest page shows the method against "no change" so you
  can see how little edge there is. Estimates only, not financial advice.
