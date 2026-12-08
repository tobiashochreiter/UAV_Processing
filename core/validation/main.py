"""
Module 6: Validation & Accuracy analysis
- Compares generated DEM and orthomosaics with DGNSS control points
- calculates RSME for Easting, Northing und Elevation
"""

import json
from pathlib import Path
import pandas as pd
import rasterio

from core.validation.control_points import load_points, to_raster_crs, add_dsm_height
from core.validation.metrics import calculate_accuracy

def validate_run(run_dir: str, uuid: str, gcp_csv: str, marker_xy_csv: str,
                 src_epsg: int = 25833) -> dict:
    """marker_xy_csv: id, x, y of the marker centre measured in the orthophoto
    (same CRS as the raster; first by hand in QGIS, later by automatic detection).
    Horizontal error is therefore measured against the visible marker centre."""
    res = Path(run_dir) / uuid / "results"
    dsm = res / "odm_dem" / "dsm.tif"
    pts = load_points(gcp_csv)

    with rasterio.open(res / "odm_orthophoto" / "odm_orthophoto.tif") as src:
        raster_crs = src.crs
    pts = to_raster_crs(pts, src_epsg, raster_crs)
    pts = add_dsm_height(pts, str(dsm))

    mk = pd.read_csv(marker_xy_csv).rename(columns={"x": "mx", "y": "my"})
    d = pts.merge(mk, on="id", how="inner")
    d["dE"], d["dN"] = d["x_r"] - d["mx"], d["y_r"] - d["my"]
    d["dH"] = d["h"] - d["h_dsm"]

    metrics = calculate_accuracy(d)
    d.to_csv(Path(run_dir) / uuid / "validation_points.csv", index=False)
    info_path = Path(run_dir) / uuid / "run_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["validation"] = metrics
    info_path.write_text(json.dumps(info, indent=2), encoding="utf-8")
    return metrics


def comparison_table(runs: list[dict]) -> pd.DataFrame:
    """One row per run for the thesis table (mode, calibration, preset, time, errors)."""
    rows = []
    for r in runs:
        v = r.get("validation", {})
        rows.append({"name": r["name"], "mode": r["mode"], "calibration": r["calibration"],
                     "preset": r["preset"], "images": r["n_images"],
                     "processing_min": (r.get("processing_s") or 0) / 60,
                     **{k: v.get(k) for k in ("n", "rmse_E", "rmse_N", "rmse_H", "rmse_xy")}})
    return pd.DataFrame(rows)