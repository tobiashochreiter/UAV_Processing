
from pathlib import Path
import pandas as pd
import exiftool
from config.handler import load_config


def update_geotags(rgb_dir: str, ppk_res_path: str , ms_dir = None, ):

  cfg = load_config()
  exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")
  bands = cfg.get("sensors", {}).get("bands", "")
  ms_bands = bands.remove("RGB")
  rgb_directory = Path(rgb_dir)

  ppk_res_df = pd.read_csv(ppk_res_path)
  
  # caps sensitive valid extention 
  valid_extensions = {".jpg", ".jpeg", ".tif", ".tiff", ".JPG", ".TIF", ".TIFF"}
  gps_tags_xmp = ["XMP:GPSLatitude","XMP:GPSLongitude","XMP:GPSAltitude"]
  gps_tags_exif = ["EXIF:GPSLatitude","EXIF:GPSLongitude","EXIF:GPSAltitude"]

  rgb_image_paths = sorted(
  [str(path) for path in rgb_directory.iterdir() if path.suffix in valid_extensions]
  )
  data_dict = {"RGB": rgb_image_paths}
  channels = ["RGB"]
  ms_paths_dict = {}

  if ms_dir:
    ms_directory = Path(ms_dir)
    
    ms_image_paths = sorted(
        [str(path) for path in ms_directory.iterdir() if path.suffix in valid_extensions]
    )
    for path in ms_image_paths:
      path_no_ending = path.rsplit(".", 1)[0]
      if "_" in path_no_ending:
        channel = path_no_ending.split("_")[-1].upper()
        if channel not in ms_paths_dict:
          ms_paths_dict[channel]=[]
        ms_paths_dict[channel].append(path)

    for channel, paths in ms_paths_dict.items():
      data_dict[channel] = paths
      channels.append(channel)

  
  df_image_paths = pd.DataFrame(data_dict)

  if not rgb_image_paths:
    print(f"No RGB Images found in {rgb_dir}.")
    return pd.DataFrame()

  # Start ExifTool once
  kwargs = {"executable": exiftool_path} if exiftool_path else {}

  with exiftool.ExifToolHelper(**kwargs) as et:
    # Zeilenweise über alle Bildaufnahmen iterieren
    for idx, row in df_image_paths.iterrows():
      if idx >= len(ppk_res_df):
        print(f"Warnung: Mehr Bilder als PPK-Ergebnisse in Zeile {idx}.")
        break

      # Get PPK-Coordinates for Image
      ppk_rgb = (
          ppk_res_df["lat_ppk"].iloc[idx],
          ppk_res_df["lon_ppk"].iloc[idx],
          ppk_res_df["height_ppk"].iloc[idx],
      )

      # --- A) update RGB-Image ---
      rgb_path = row.get("RGB")
      rgb_orig_coords = None
      
      if pd.notna(rgb_path):
        meta_rgb = et.get_metadata(rgb_path)[0]
        rgb_orig_coords = (
            meta_rgb.get(gps_tags_xmp[0]),
            meta_rgb.get(gps_tags_xmp[1]),
            meta_rgb.get(gps_tags_xmp[2]),
        )

        # Write new tags
        new_tags_rgb = {
            gps_tags_xmp[0]: ppk_rgb[0],
            gps_tags_xmp[1]: ppk_rgb[1],
            gps_tags_xmp[2]: ppk_rgb[2],
            gps_tags_exif[0]: ppk_rgb[0],
            gps_tags_exif[1]: ppk_rgb[1],
            gps_tags_exif[2]: ppk_rgb[2]
        }
        et.set_tags(rgb_path, tags=new_tags_rgb, params=["-overwrite_original"])

      # --- B) Update Multispectral-bands ---
      if ms_dir and rgb_orig_coords and all(v is not None for v in rgb_orig_coords):
        for channel in channels:
          if channel == "RGB":
            continue
          
          ms_path = row.get(channel)
          if pd.notna(ms_path):
            meta_ms = et.get_metadata(ms_path)[0]
            ms_orig_coords = (
                meta_ms.get(gps_tags_xmp[0]),
                meta_ms.get(gps_tags_xmp[1]),
                meta_ms.get(gps_tags_xmp[2]),
            )

            if all(v is not None for v in ms_orig_coords):
              # Calculate offset of MS: orig_ms - orig_rgb + ppk_rgb
              gps_corr_ms = tuple(
                  x - y + z for x, y, z in zip(ms_orig_coords, rgb_orig_coords, ppk_rgb)
              )
              
              new_tags_ms = {
                  gps_tags_xmp[0]: gps_corr_ms[0],
                  gps_tags_xmp[1]: gps_corr_ms[1],
                  gps_tags_xmp[2]: gps_corr_ms[2],
                  gps_tags_exif[0]: gps_corr_ms[0],
                  gps_tags_exif[1]: gps_corr_ms[1],
                  gps_tags_exif[2]: gps_corr_ms[2],
              }
              et.set_tags(ms_path, tags=new_tags_ms, params=["-overwrite_original"])

  print("Alle Geotags erfolgreich aktualisiert und zurückgeschrieben!")
  return df_image_paths



