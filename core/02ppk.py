"""
Modul 2: Automatisierte PPK-Nachberechnung (RTKlib)
- Steuert RTKlib (rnx2rtkp) per Subprocess an
- Verrechnet Drohnen-OBS-Daten mit Basisstation/EPOS-RINEX
- Aktualisiert die Bild-Georeferenzierung
"""

def run_ppk_processing(obs_file: str, nav_file: str, base_file: str) -> str:
    """Startet den RTKlib-PPK-Prozess."""
    print("[PPK] Starte RTKlib PPK-Nachberechnung...")
    # TODO: Subprocess-Call an rnx2rtkp
    return "path/to/pos_file.pos"
