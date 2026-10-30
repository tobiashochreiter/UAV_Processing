"""
Modul 3: Radiometrische Kalibrierung
- Erkennt automatisch das Reflectance Panel vor/nach dem Flug
- Liest Sun-Sensor-Metadaten (Solar Irradiance) aus XMP
- Berechnet Kalibrierungsfaktoren für Reflexionswerte
"""

def detect_reflectance_panel(image_path: str):
    """Erkennt die graue Kalibrierfläche im Bild."""
    print(f"[Radiometry] Suche Panel in: {image_path}")
    # TODO: Target-Erkennung (z.B. ARuco oder Thresholding)
    return None

def apply_sun_sensor_correction(image_metadata: dict):
    """Gleicht Lichtschwankungen während des Fluges via Sun Sensor aus."""
    print("[Radiometry] Berechne Sun-Sensor-Korrektur...")
    pass
