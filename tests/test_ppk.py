import exiftool
import sys
import os
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from config.handler import load_config
from utils.geodesy import geodetic_distance

cfg = load_config()
exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")

test_metadata = dict()
source_path = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Images_manual_PPK_emlid_studio\RGB_M02"
images_names = ["DJI_20260826103451_0002_D.JPG"]
for image_name in images_names:
  with exiftool.ExifToolHelper(executable=exiftool_path) as et:
    metadata = et.get_metadata(f"{source_path}/{image_name}")
    test_metadata = metadata[0]

test_metadata["XMP:AbsoluteAltitude"] = float(test_metadata["XMP:AbsoluteAltitude"][1:])

ref_coords = (test_metadata["XMP:GPSLatitude"], test_metadata["XMP:GPSLongitude"], test_metadata["XMP:AbsoluteAltitude"])


ppk_results = pd.read_csv(r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\RTK\DJI_202608261030_020_Doesen-M3multispectral02_PPKOBS_ppk.csv")
img_no =2
ppk_coords = (ppk_results["lat_ppk"].iloc[img_no-1], ppk_results["lon_ppk"].iloc[img_no-1], ppk_results["height_ppk"].iloc[img_no-1])
org_coords = (ppk_results["lat"].iloc[img_no-1], ppk_results["lon"].iloc[img_no-1], ppk_results["ellh"].iloc[img_no-1])

hor_diff_ppk = geodetic_distance(ref_coords[0], ref_coords[1], ppk_coords[0], ppk_coords[1])
hor_diff_org = geodetic_distance(ref_coords[0], ref_coords[1], org_coords[0], org_coords[1])
height_diff_ppk = abs(ref_coords[2] - ppk_coords[2])
height_diff_org = abs(ref_coords[2] - org_coords[2])


print(f"Horizontal difference (PPK): {hor_diff_ppk:.3f} m")
print(f"Height difference (PPK): {height_diff_ppk:.3f} m")

print(f"Horizontal difference (Original): {hor_diff_org:.3f} m")
print(f"Height difference (Original): {height_diff_org:.3f} m")