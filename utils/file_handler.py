"""
Ordner- und Dateiverwaltung
"""
import os
import re
import json
from pathlib import Path
from collections import Counter

CAP_RE = re.compile(r"_(\d{4,})_[A-Za-z_]+\.\w+$")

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

def channel_from_file(path: str) -> str | None:
    """Return the channel suffix of a DJI file name (e.g. 'G', 'RE', 'NIR', 'D'), or None."""
    stem = Path(path).stem
    return stem.rsplit("_", 1)[-1].upper() if "_" in stem else None


def dir_to_paths(directory: str) -> list[Path]:
    """All still images (jpg/jpeg/tif/tiff, any case) directly inside a folder."""
    dir_path = Path(directory).resolve()
    valid = {".jpg", ".jpeg", ".tif", ".tiff"}
    return sorted(p for p in dir_path.iterdir() if p.is_file() and p.suffix.lower() in valid)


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


def build_capture_index(dirs: list[str]) -> dict[int, dict[str, str]]:
    """Map capture id (number in the file name) -> {channel suffix: file path}."""
    index: dict[int, dict[str, str]] = {}
    for d in dirs:
        if not d or not Path(d).is_dir():
            continue
        for path in dir_to_paths(d):
            m = CAP_RE.search(path.name)
            channel = channel_from_file(str(path))
            if m and channel:
                index.setdefault(int(m.group(1)), {})[channel] = str(path)
    return index


def load_or_build_index(dirs: list[str], cache_file: str) -> dict[int, dict[str, str]]:
    """Index of capture id -> {channel: path}, cached as JSON.
    The cache is rebuilt when the file count of any folder changed."""
    dirs = [d for d in dirs if d and Path(d).is_dir()]
    counts = {d: len(dir_to_paths(d)) for d in dirs}   # cheap validation
    cache = Path(cache_file)
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("counts") == counts:
                return {int(k): v for k, v in data["index"].items()}
        except Exception:
            pass   # corrupt cache: rebuild
    index = build_capture_index(dirs)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"counts": counts, "index": index}), encoding="utf-8")
    return index


def first_file(dir_path: str, ext: str, exclude=("previous_pos",)) -> str:
    if not dir_path:
        return ""
    candidates = (
        str(f)
        for f in find_file(dir_path, ext)
        if not any(x in Path(f).parts for x in exclude)
    )
    return min(candidates, default="")


def ensure_dir(dir_path: str):
    """Erstellt Ordner, falls er nicht existiert."""
    os.makedirs(dir_path, exist_ok=True)

