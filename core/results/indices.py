import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))

import numpy as np, rasterio
from core.radiometry.main import REFLECTANCE_SCALE


INDICES = {
    "NDVI":  ("(NIR - Red) / (NIR + Red)", {"NIR", "Red"}),
    "NDRE":  ("(NIR - RedEdge) / (NIR + RedEdge)", {"NIR", "RedEdge"}),
    "GNDVI": ("(NIR - Green) / (NIR + Green)", {"NIR", "Green"}),
}


def compute_index(ortho: str, name: str, out_path: str = None) -> str:
    """Compute a spectral index from an ODM orthophoto and save it as float32 GeoTIFF."""
    try: ortho_path = Path(ortho)
    except: return None
    if not out_path: #if output path not specified, put index beside orthophoto
        out_path = str(ortho_path.parent / name)

    expr, needed = INDICES[name]
    with rasterio.open(ortho) as src:
        names = list(src.descriptions)
        missing = needed - set(names)
        if missing:
            raise ValueError(f"Bands missing in orthophoto: {sorted(missing)}")
        bands = {n: src.read(names.index(n) + 1).astype("float32") / REFLECTANCE_SCALE
                 for n in needed}
        valid = src.dataset_mask() > 0
        with np.errstate(divide="ignore", invalid="ignore"):
            idx = eval(expr, {"__builtins__": {}}, bands)   # fixed expressions from INDICES only
        idx = np.where(valid & np.isfinite(idx), idx, np.nan).astype("float32")
        profile = src.profile | {"count": 1, "dtype": "float32", "nodata": np.nan, "compress": "deflate"}
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(idx, 1)
            dst.set_band_description(1, name)
    return out_path



if __name__ == "__main__":
    dir = Path(r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\odm_data\7345f604-5997-45b8-bd82-8835b3ee7120\odm_orthophoto")
    compute_index(dir / "odm_orthophoto.original.tif","NDVI",dir / "NDVI.tif")