"""Load surveyed control points, average repeats, read Ortho/DSM values at the points."""
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
import re
import cv2
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window
import matplotlib.pyplot as plt
from pyproj import Transformer

CRS_NAMES = {"ETRS89 / UTM zone 33N": 25833}


def load_points(csv_path: str, remove_outliers: bool =True, roles_csv: str | None = None) -> pd.DataFrame:
    """Return one row per point: id, x, y, h, n_meas, role, stable.
    Repeated measurements (name ends with ' <n>') are averaged."""
    df = pd.read_csv(csv_path)
    df["id"] = df["Name"].astype(str).str.replace(r"\s+\d+$", "", regex=True).str.strip()
    if remove_outliers:
        df = _remove_outliers(df)

    out = (df.groupby("id")
             .agg(x=("Easting", "mean"), y=("Northing", "mean"),
                  h=("Ellipsoidal height", "mean"), n_meas=("Name", "count"),
                  h_std=("Ellipsoidal height", "std"), crs=("CS name", "first"))
             .reset_index())
    out["role"], out["stable"] = "check", True       # defaults
    if roles_csv:                                     # columns: id, role (gcp/check), stable (1/0)
        r = pd.read_csv(roles_csv)
        out = out.drop(columns=["role", "stable"]).merge(r, on="id", how="left")
        out["role"] = out["role"].fillna("check")
        out["stable"] = out["stable"].fillna(1).astype(bool)
    return out


def to_raster_crs(points: pd.DataFrame, src_epsg: int, raster_crs) -> pd.DataFrame:
    """Transform point coordinates into the CRS of the raster."""
    t = Transformer.from_crs(src_epsg, raster_crs, always_xy=True)
    x, y = t.transform(points["x"].values, points["y"].values)
    return points.assign(x_r=x, y_r=y)


def sample_raster(path: str, xs, ys, band: int = 1, method: str = "nearest"):
    """Values of a raster at coordinates (nearest pixel; NaN outside or nodata)."""
    with rasterio.open(path) as src:
        vals = np.array([v[0] for v in src.sample(list(zip(xs, ys)), indexes=band)], dtype=float)
        if src.nodata is not None:
            vals[vals == src.nodata] = np.nan
    return vals


def add_dsm_height(points: pd.DataFrame, dsm_path: str) -> pd.DataFrame:
    """Height from the DSM at each point (needs x_r / y_r)."""
    return points.assign(h_dsm=sample_raster(dsm_path, points["x_r"], points["y_r"]))


def detect_target(rgb_path: str, x: float, y: float, radius_m: float = 10.0):
    """Search a window around map position (x, y). Returns dict or None."""
    with rasterio.open(rgb_path) as src:
        r, c = src.index(x, y)
        px = int(radius_m / abs(src.res[0]))
        win = rasterio.windows.Window(c - px, r - px, 2 * px, 2 * px)
        img = np.dstack([src.read(i, window=win, boundless=True, fill_value=0) for i in (1, 2, 3)])
        transform = src.window_transform(win)
    if img.max() == 0:
        return None
    hsv = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_RGB2HSV)
    # yellow hue ~ 20-35 in OpenCV; tune S/V thresholds on your data
    mask = cv2.inRange(hsv, (15, 90, 90), (40, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, stats, cents = cv2.connectedComponentsWithStats(mask)
    if n < 2:
        return None
    # largest component closest to the window centre
    best = max(range(1, n), key=lambda i: stats[i, cv2.CC_STAT_AREA])
    cx, cy = cents[best]
    X, Y = transform * (cx, cy)
    return {"x": X, "y": Y, "area_px": int(stats[best, cv2.CC_STAT_AREA]),
            "dist_m": float(np.hypot(X - x, Y - y))}


def plot_detected_target(rgb_path: str, x: float, y: float, radius_m: float = 10.0):

    target = detect_target(rgb_path,x,y,radius_m=radius_m)
    x_det = target.get('x')
    y_det = target.get('y')
    with rasterio.open(rgb_path) as src:
        r, c = src.index(x_det, y_det)
        px = 10* int(radius_m / abs(src.res[0]))
        win = Window(c - px, r - px, 2 * px, 2 * px)
        img = np.dstack([
            src.read(i, window=win, boundless=True, fill_value=0)
            for i in (1, 2, 3)
        ])
        t = src.window_transform(win)

    h, w = img.shape[:2]
    xmin, ymax = t * (0, 0)
    xmax, ymin = t * (w, h)

    plt.figure(figsize=(5, 5))
    plt.imshow(img.astype(np.uint8), extent=[xmin, xmax, ymin, ymax])
    plt.scatter(x, y, c="red", marker="x", s=100, linewidths=2)
    plt.axis("equal")
    plt.show()



def _remove_outliers(
    group: pd.DataFrame,
    cols=("Easting", "Northing", "Ellipsoidal height"),
    max_dev: float = 0.05,  
    min_keep: int = 2, 
    ) -> pd.DataFrame:
    if len(group) <= min_keep:
        return group

    # Euklidischer Abstand jedes Punktes zum Median der Gruppe
    med = group[list(cols)].median()
    dist = np.linalg.norm(group[list(cols)].to_numpy() - med.to_numpy(), axis=1)

    mask = dist <= max_dev

    if mask.sum() < min_keep:
        return group

    return group.loc[mask]


if __name__ == "__main__":
    test_img = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\RGB\DJI_20260826103828_0110_D.JPG"
    #print(detect_target(test_img,840,1480))
    plot_detected_target(test_img,840,1480)