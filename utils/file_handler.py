"""
Ordner- und Dateiverwaltung
"""
import os
from pathlib import Path
from collections import Counter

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


def collect_images(dirs: list[str], channels: set[str]) -> list[str]:
    """Collect image paths from the given directories that belong to the given channels.

    Empty or missing directory strings are skipped, so the same call works
    when no multispectral directory exists (RGB-only flights).
    """
    files = []
    for d in dirs:
        if not d or not Path(d).is_dir():
            continue
        for path in dir_to_paths(d):
            if channel_from_file(str(path)) in channels:
                files.append(str(path))
    return sorted(files)


def count_images_per_channel(dirs: list[str]) -> dict[str, int]:
    """Count images per channel suffix."""
    counter = Counter()
    for d in dirs:
        if not d or not Path(d).is_dir():
            continue
        for path in dir_to_paths(d):
            channel = channel_from_file(str(path))
            if channel:
                counter[channel] += 1
    return dict(counter)


def ensure_dir(dir_path: str):
    """Erstellt Ordner, falls er nicht existiert."""
    os.makedirs(dir_path, exist_ok=True)
