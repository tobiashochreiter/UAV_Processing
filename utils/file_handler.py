"""
Ordner- und Dateiverwaltung
"""
import os
from pathlib import Path

def find_file(dir_path:str, datatype:str)-> list[str]:
    directory = Path(dir_path)
    if not directory.is_dir():
        print(f"Directory not found: {directory}")
        return []

    # Ensure ending begins with dot (eg.: .obs)
    ext = datatype.lower()
    if not ext.startswith("."):
        ext = f".{ext}"
    found_files = [str(p.resolve()) for p in directory.rglob("*") if p.suffix.lower() == ext]

    return found_files



def ensure_dir(dir_path: str):
    """Erstellt Ordner, falls er nicht existiert."""
    os.makedirs(dir_path, exist_ok=True)
