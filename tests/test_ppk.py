
import sys
import os
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))

import exiftool
import pandas as pd
import numpy as np
from utils.file_handler import dir_to_paths

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from config.handler import load_config
from utils.geodesy import geodetic_distance

cfg = load_config()
exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")
num_imgs=10

test_metadata = dict()
source_path = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Images_manual_PPK_emlid_studio\RGB_M02"
images_names = dir_to_paths(source_path)


ppk_results = pd.read_csv(r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\RTK\DJI_202608261030_020_Doesen-M3multispectral02_PPKOBS_ppk.csv")

img_dir = Path(source_path)
executable = exiftool_path or None

with exiftool.ExifToolHelper(executable=executable) as et:
    for img_no in range(1, num_imgs + 1):
        ppk_coords = (
            ppk_results["lat_ppk"].iloc[img_no - 1],
            ppk_results["lon_ppk"].iloc[img_no - 1],
            ppk_results["height_ppk"].iloc[img_no - 1],
        )
        org_coords = (
            ppk_results["lat"].iloc[img_no - 1],
            ppk_results["lon"].iloc[img_no - 1],
            ppk_results["ellh"].iloc[img_no - 1],
        )

        entry = Path(images_names[img_no - 1])
        img_path = entry if entry.is_absolute() or entry.parent != Path(".") else img_dir / entry

        metadata = et.get_metadata([str(img_path)])
        test_metadata = metadata[0]

        test_metadata["XMP:AbsoluteAltitude"] = float(str(test_metadata["XMP:AbsoluteAltitude"]).lstrip("+"))
        ref_coords = (
            test_metadata["XMP:GPSLatitude"],
            test_metadata["XMP:GPSLongitude"],
            test_metadata["XMP:AbsoluteAltitude"],
        )

        hor_diff_ppk = geodetic_distance(ref_coords[0], ref_coords[1], ppk_coords[0], ppk_coords[1])
        hor_diff_org = geodetic_distance(ref_coords[0], ref_coords[1], org_coords[0], org_coords[1])
        height_diff_ppk = abs(ref_coords[2] - ppk_coords[2])
        height_diff_org = abs(ref_coords[2] - org_coords[2])

        print(f"\nImg No.{img_no}\n\t\t[PPK]\t\t[Emlid]")
        print(f"hor. diff.:\t {hor_diff_ppk:.3f} m\t{hor_diff_org:.3f} m")
        print(f"height diff.:\t {height_diff_ppk:.3f} m\t{height_diff_org:.3f} m")
