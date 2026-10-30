"""
Ordner- und Dateiverwaltung
"""
import os

def ensure_dir(dir_path: str):
    """Erstellt Ordner, falls er nicht existiert."""
    os.makedirs(dir_path, exist_ok=True)
