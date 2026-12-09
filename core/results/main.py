"""
Modul 5: Visualize results and calculate indices
- Vizualizes the calculated orhtomosaic and DEM
- Calculates indices from multispectral images
"""
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
import numpy as np
import rasterio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from core.results.indices import compute_index, INDICES
from utils.raster import preview_shape, read_band, read_mask
from core.radiometry.main import REFLECTANCE_SCALE

# value range and colormap per index
STYLE = {"NDVI": (-0.2, 0.9, "RdYlGn"), 
         "NDRE": (-0.1, 0.6, "RdYlGn"), 
         "GNDVI": (-0.2, 0.9, "RdYlGn")}


def index_path(run_results: str, name: str) -> Path:
    """Cache location of a computed index next to the orthophoto."""
    return Path(run_results) / "indices" / f"{name}.tif"


def get_index(ortho: str, run_results: str, name: str, force: bool = False) -> str:
    """Compute the index only if it is not cached yet."""
    out = index_path(run_results, name)
    if force or not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        compute_index(ortho, name, str(out))
    return str(out)


def visualize_index(tif: str, name: str, max_size: int = 1500):
    """Return a matplotlib figure of an index GeoTIFF (downsampled while reading)."""
    vmin, vmax, cmap = STYLE.get(name, (None, None, "viridis"))
    with rasterio.open(tif) as src:
        shape = preview_shape(src, max_size)
        data = src.read(1, out_shape=shape, masked=True)
        ext = (src.bounds.left, src.bounds.right, src.bounds.bottom, src.bounds.top)
    fig, ax = plt.subplots(figsize=(9, 7))
    im = ax.imshow(data, cmap=cmap, vmin=vmin, vmax=vmax, extent=ext)
    ax.set_title(name)
    ax.set_xlabel("Easting"); ax.set_ylabel("Northing")
    fig.colorbar(im, ax=ax, shrink=0.8)
    return fig

def index_preview(ortho: str, name: str, max_size: int = 1500):
    """Compute an index on a downsampled copy of the ortho (fast, for display only).
    Returns (float32 array with NaN for invalid pixels, extent)."""
    expr, needed = INDICES[name]
    with rasterio.open(ortho) as src:
        bands = {n: read_band(src, n, scale=REFLECTANCE_SCALE, max_size=max_size) for n in needed}
        valid = read_mask(src, max_size)
        ext = (src.bounds.left, src.bounds.right, src.bounds.bottom, src.bounds.top)
    with np.errstate(divide="ignore", invalid="ignore"):
        idx = eval(expr, {"__builtins__": {}}, bands)   # fixed expressions from INDICES only
    return np.where(valid & np.isfinite(idx), idx, np.nan).astype("float32"), ext


def plot_index(data: np.ndarray, extent, name: str):
    """Matplotlib figure from an already computed (preview) array."""
    vmin, vmax, cmap = STYLE.get(name, (None, None, "viridis"))
    fig, ax = plt.subplots(figsize=(9, 7))
    im = ax.imshow(data, cmap=cmap, vmin=vmin, vmax=vmax, extent=extent)
    ax.set_title(f"{name} (preview)")
    ax.set_xlabel("Easting")
    ax.set_ylabel("Northing")
    fig.colorbar(im, ax=ax, shrink=0.8)
    return fig


if __name__ == "__main__":

    dir = Path(r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\odm_data\7345f604-5997-45b8-bd82-8835b3ee7120\odm_orthophoto")
    index_tif = dir / "NDVI.tif"
    visualize_index(index_tif,"NDVI")

