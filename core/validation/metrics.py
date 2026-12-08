"""Accuracy metrics from differences between measured and extracted values."""
import numpy as np
import pandas as pd


def rmse(d) -> float:
    d = np.asarray(d, float); d = d[~np.isnan(d)]
    return float(np.sqrt(np.mean(d**2))) if d.size else np.nan


def calculate_accuracy(diff: pd.DataFrame) -> dict:
    """diff columns: dE, dN, dH (measured minus model). Returns RMSE, bias, std, CE90, LE90."""
    dxy = np.hypot(diff["dE"], diff["dN"])
    out = {"n": int(diff[["dE", "dN", "dH"]].dropna(how="all").shape[0])}
    for c in ("dE", "dN", "dH"):
        out[f"rmse_{c[1]}"] = rmse(diff[c])
        out[f"bias_{c[1]}"] = float(diff[c].mean())
        out[f"std_{c[1]}"] = float(diff[c].std())
    out["rmse_xy"] = rmse(dxy)
    out["ce90"] = float(np.nanpercentile(dxy, 90)) if dxy.notna().any() else np.nan
    out["le90"] = float(np.nanpercentile(np.abs(diff["dH"]), 90)) if diff["dH"].notna().any() else np.nan
    return out