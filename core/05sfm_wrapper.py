"""
Modul 5: OpenDroneMap (ODM) Schnittstelle
- Übergibt georeferenzierte und ausgerichtet Bilder an PyODM / NodeODM
- Startet SfM-Rekonstruktion (Punktwolke, DEM, Orthomosaik)
"""

def run_odm_pipeline(image_folder: str, options: dict = None):
    """Sendet Verarbeitungsauftrag an NodeODM-Server."""
    print("[SfM] Starte OpenDroneMap-Prozessierung...")
    # TODO: Integration von PyODM (NodeClient)
    return "path/to/odm_results"
