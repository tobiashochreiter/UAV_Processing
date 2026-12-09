"""Raster helpers: band access by name, scaled reading, quick-look previews."""
import numpy as np
import rasterio
from rasterio.enums import Resampling

def band_index(src, name: str) -> int:
    """1-based band index from the GeoTIFF band descriptions (ODM writes Red, Green, ...)."""
    names = list(src.descriptions)
    if name not in names:
        raise ValueError(f"Band '{name}' not found, available: {names}")
    return names.index(name) + 1


def read_band(src, name: str, scale: float = 1.0, max_size: int | None = None) -> np.ndarray:
    """Read one band by name as float32 divided by `scale`.
    max_size: longest side in pixels; the raster is resampled while reading (no full load)."""
    shape = preview_shape(src, max_size)
    data = src.read(band_index(src, name), out_shape=shape, resampling=Resampling.average)
    return data.astype("float32") / scale


def read_mask(src, max_size: int | None = None) -> np.ndarray:
    """Valid-pixel mask (alpha band or nodata) at the same preview size."""
    shape = preview_shape(src, max_size)
    return src.dataset_mask(out_shape=shape) > 0


def preview_rgb(path: str, bands=("Red", "Green", "Blue"), max_size: int = 1500,
                scale: float | None = None) -> np.ndarray:
    """Quick-look image (H, W, 3, uint8) with percentile stretch. Works for the RGB ortho
    (uint8 -> bands by position if no names) and for MS ortho with names."""
    with rasterio.open(path) as src:
        names = list(src.descriptions)
        if all(b in names for b in bands):
            arrs = [read_band(src, b, max_size=max_size) for b in bands]
        else:
            idx = [1, 2, 3]
            shape = preview_shape(src, max_size)
            arrs = [src.read(i, out_shape=shape, resampling=Resampling.average).astype("float32") for i in idx]
        mask = read_mask(src, max_size)
    img = np.dstack(arrs)
    lo, hi = np.nanpercentile(img[mask], [2, 98]) if mask.any() else (0, 1)
    img = np.clip((img - lo) / max(hi - lo, 1e-9), 0, 1)
    img[~mask] = 1.0
    return (img * 255).astype("uint8")


def build_overviews(path: str, factors=(2, 4, 8, 16, 32)) -> bool:
    """Add internal overviews if missing. COGs already have them and are left untouched.
    Returns True if overviews were built."""
    with rasterio.open(path) as ds:
        if ds.overviews(1):
            return False
    with rasterio.open(path, "r+", IGNORE_COG_LAYOUT_BREAK="YES") as ds:
        ds.build_overviews(list(factors), Resampling.average)
        ds.update_tags(ns="rio_overview", resampling="average")
    return True


def preview_shape(src, max_size):
    if not max_size or max(src.height, src.width) <= max_size:
        return (src.height, src.width)
    f = max_size / max(src.height, src.width)
    return (max(1, int(src.height * f)), max(1, int(src.width * f)))

