"""Write PPK coordinates into image metadata, matched by capture id."""
from pathlib import Path

import exiftool
import pandas as pd

from config.handler import load_config
from utils.file_handler import load_or_build_index, dir_to_paths
from utils.geodesy import geodetic_distance


from utils.file_handler import channel_from_file

READ_TAGS = ["EXIF:GPSLatitude", "EXIF:GPSLatitudeRef",
             "EXIF:GPSLongitude", "EXIF:GPSLongitudeRef",
             "EXIF:GPSAltitude", "EXIF:GPSAltitudeRef"]



def update_geotags(rgb_dir: str, ppk_res_path: str , ms_dir: str | None = None, sync_cal: bool = True)-> pd.DataFrame:
  """RGB gets the PPK position. MS bands get ms_orig - rgb_orig + ppk_rgb
    (keeps the physical offset between the cameras)."""
  cfg = load_config()

  exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")
  kwargs = {"executable": exiftool_path} if exiftool_path else {}
  
  # MRK image_id == capture number in the file name
  ppk = pd.read_csv(ppk_res_path).drop_duplicates("image_id").set_index("image_id")
  index = load_or_build_index([rgb_dir, ms_dir], str(Path(rgb_dir).parent / "_index.json"))
  if not index:
      print("No images found.")
      return pd.DataFrame()

  rows, no_ppk, no_rgb = [], [], 0
  with exiftool.ExifToolHelper(**kwargs) as et:
    for cap_id, files in sorted(index.items()):
      if cap_id not in ppk.index:
        no_ppk.append(cap_id)
        continue

      new_rgb = tuple(float(ppk.loc[cap_id, c]) for c in ("lat_ppk", "lon_ppk", "height_ppk"))

      # Read all old coordinates of this capture BEFORE writing anything
      metas = et.get_tags(list(files.values()), tags=READ_TAGS)
      old = {ch: _read_coords(m) for ch, m in zip(files, metas)}
      rgb_old = old.get("D")

      for ch, path in files.items():
        if ch == "D":
            new = new_rgb
        elif rgb_old and old[ch]:
            new = tuple(m - r + p for m, r, p in zip(old[ch], rgb_old, new_rgb))
        else:
            no_rgb += 1   # band without RGB reference or without GPS
            continue
        et.set_tags(path, tags=_gps_tags(*new), params=["-overwrite_original"])
        if ch == "D" and old[ch]:
            shift = geodetic_distance(*old[ch][:2], *new[:2], old[ch][2], new[2])
            rows.append({"capture_id": cap_id, "shift_m": shift,
                          "dh_m": new[2] - old[ch][2]})

    if sync_cal:
      for d in (rgb_dir, ms_dir):
          cal = Path(f"{d}_cal") if d else None
          if cal and cal.is_dir():
            print(f"[Geotag] {_sync_cal(et, d, cal)} files synced to {cal.name}")
    
    df = pd.DataFrame(rows)
    if no_ppk:
        print(f"[Geotag] Warning: {len(no_ppk)} captures without PPK row, e.g. {no_ppk[:5]}")
    if no_rgb:
        print(f"[Geotag] Warning: {no_rgb} MS files skipped (no RGB reference in same capture)")
    if not df.empty:
        print(f"[Geotag] RGB shift to PPK: mean {df.shift_m.mean():.3f} m, max {df.shift_m.max():.3f} m, "
              f"mean height diff {df.dh_m.mean():+.3f} m")
    return df



def _read_coords(meta: dict):
  """Signed (lat, lon, alt) from EXIF tags, or None if incomplete."""
  lat, lon, alt = (meta.get("EXIF:GPSLatitude"), meta.get("EXIF:GPSLongitude"),
                    meta.get("EXIF:GPSAltitude"))
  if lat is None or lon is None or alt is None:
      return None
  lat = float(lat) * (-1 if meta.get("EXIF:GPSLatitudeRef") == "S" else 1)
  lon = float(lon) * (-1 if meta.get("EXIF:GPSLongitudeRef") == "W" else 1)
  alt = float(alt) * (-1 if meta.get("EXIF:GPSAltitudeRef") in (1, "1") else 1)
  return lat, lon, alt


def _gps_tags(lat: float, lon: float, alt: float) -> dict:
  return {
      "EXIF:GPSLatitude": abs(lat), "EXIF:GPSLatitudeRef": "N" if lat >= 0 else "S",
      "EXIF:GPSLongitude": abs(lon), "EXIF:GPSLongitudeRef": "E" if lon >= 0 else "W",
      "EXIF:GPSAltitude": abs(alt), "EXIF:GPSAltitudeRef": 0 if alt >= 0 else 1,
      "XMP:GPSLatitude": lat, "XMP:GPSLongitude": lon, "XMP:AbsoluteAltitude": alt,
  }


def _sync_cal(et, src_dir: str, cal_dir: Path) -> int:
    """Copy the (already updated) GPS tags from the originals to the _cal copies."""
    n = 0
    for p in dir_to_paths(str(cal_dir)):
        src = Path(src_dir) / p.name
        if src.is_file():
            et.execute("-TagsFromFile", str(src), "-gps:all",
                       "-xmp:GPSLatitude", "-xmp:GPSLongitude", "-xmp:AbsoluteAltitude",
                       "-overwrite_original", str(p))
            n += 1
    return n

