"""
Modul 1: Precheck & Metadaten-Scan
- Liest EXIF/XMP-Metadaten der UAV-Bilder aus
- Prüft RTK-Fix-Status und Koordinaten
- Filtert unscharfe oder fehlerhafte Bilder
"""

def scan_metadata(image_folder: str) -> dict:
    """Liest EXIF/XMP-Tags aller Bilder in einem Ordner aus."""
    print(f"[Precheck] Scanne Metadaten in: {image_folder}")
    # TODO: Integration von ExifTool oder exifread/pyexif
    return {"status": "success", "image_count": 0}

def filter_quality(image_folder: str, blur_threshold: float = 100.0) -> list:
    """Filtert unscharfe Bilder basierend auf Varianz des Laplace-Operators."""
    print("[Precheck] Prüfe Bildschärfe...")
    # TODO: OpenCV Laplace-Filter
    return []
