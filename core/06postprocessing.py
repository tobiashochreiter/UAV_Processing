"""
Modul 6: Postprocessing & Indizes-Berechnung
- Berechnet Vegetationsindizes (NDVI, NDRE etc.) aus GeoTIFFs
- Exportiert finale Rasterkarten
"""

def calculate_ndvi(nir_path: str, red_path: str, output_path: str):
    """Berechnet NDVI: (NIR - Red) / (NIR + Red) mittels Rasterio."""
    print("[Postprocessing] Berechne NDVI-Raster...")
    # TODO: Rasterio NumPy-Array Berechnung
    pass
