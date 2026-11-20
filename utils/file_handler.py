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

def channel_from_file(path:str):
    path_str = str(path)
    path_no_ending = path_str.rsplit(".", 1)[0]
    if "_" in path_no_ending:
        channel = path_no_ending.split("_")[-1].upper()
    return channel


def dir_to_paths(directory: str):
    dir_path = Path(directory).resolve()
    valid_extensions = {".jpg", ".jpeg", ".tif", ".tiff", ".JPG", ".TIF", ".TIFF"}
    return [p for p in dir_path.iterdir() if p.suffix in valid_extensions]


def ensure_dir(dir_path: str):
    """Erstellt Ordner, falls er nicht existiert."""
    os.makedirs(dir_path, exist_ok=True)
