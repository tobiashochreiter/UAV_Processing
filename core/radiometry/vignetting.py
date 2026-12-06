"""Vignetting correction from the DJI XMP tags (polynomial + center in pixels)."""
from functools import lru_cache

import numpy as np

VIGNETTE_TAGS = ["XMP:VignettingPolynomial", "XMP:VignettingCenter"]

# "multiply": DN * e(r)  (assumes edges are darkened and e > 1 there)
# "divide":   DN / e(r)  (MicaSense-style convention)
# Confirm with radial_profile() on a homogeneous image before trusting it.
VIGNETTE_MODE = "multiply"

def read_vignetting(meta: dict):
    """Return (poly, center) as tuples from an ExifTool metadata dict, or None."""
    poly = meta.get("XMP:VignettingPolynomial")
    center = meta.get("XMP:VignettingCenter")
    if poly is None or center is None:
        return None
    try:
        poly = tuple(float(p) for p in np.atleast_1d(poly))
        center = tuple(float(c) for c in np.atleast_1d(center))
    except (TypeError, ValueError):
        return None
    return (poly, center) if len(center) == 2 and poly else None

@lru_cache(maxsize=8)
def vignette_factor(shape: tuple, poly: tuple, center: tuple, mode: str = VIGNETTE_MODE):
    """Per-pixel multiplicative factor (float32), cached for repeated images."""
    h, w = shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot(x - center[0], y - center[1])
    e = np.ones_like(r)
    for i, k in enumerate(poly):
        e += k * r ** (i + 1)
    e = np.clip(e, 1e-3, None)          # guard against zero/negative values
    return (e if mode == "multiply" else 1.0 / e).astype(np.float32)


def apply_vignetting(dn: np.ndarray, vig, mode: str = VIGNETTE_MODE) -> np.ndarray:
    """dn: float32 image (black level already subtracted). vig: (poly, center) or None."""
    if vig is None:
        return dn
    poly, center = vig
    return dn * vignette_factor(dn.shape[:2], poly, center, mode)


def radial_profile(img: np.ndarray, center, bins: int = 12) -> list[float]:
    """Mean value per radial ring: use it to check the correction on a homogeneous image."""
    h, w = img.shape[:2]
    cx, cy = center
    y, x = np.mgrid[0:h, 0:w]
    r_max = min(cx, cy, w - 1 - cx, h - 1 - cy)
    r = np.hypot(x - cx, y - cy)
    edges = np.linspace(0, r_max, bins + 1)
    return [float(img[(r >= a) & (r < b)].mean()) for a, b in zip(edges[:-1], edges[1:])]