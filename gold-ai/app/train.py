"""Retrain the premium model from data/listings.csv (run from inside app/)."""
import gold_core

print(gold_core.train()["metrics"])
