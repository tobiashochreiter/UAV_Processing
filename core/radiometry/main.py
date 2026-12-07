import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
import os
import tempfile
import cv2
import numpy as np
import pandas as pd
from pathlib import Path
import statistics
from collections import defaultdict
import exiftool
from utils.file_handler import channel_from_file, dir_to_paths
from config.handler import load_config
from core.radiometry.panel_detector import detect_reflectance_panel
from core.radiometry.vignetting import VIGNETTE_TAGS, read_vignetting, apply_vignetting

"""
Modul 3: Radiometric Calibration
- Detects panels automatically
- Reads sun sensor data
- Calculates Calibration values per image
"""
REFLECTANCE_SCALE = 65535.0   # output: uint16, 1.0 reflectance = 65535

cfg = load_config()
exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")

def extract_panel_values(image_path: str, black_level: float = 0.0, vig = None):
    """
    1. Detect panel
    2. Cut the area of the panel
    3. Average the grey values per channel
    """
    # 1. Call detection function
    panel_detection= detect_reflectance_panel(image_path)
    
    if panel_detection is None:
        return None

    panel_pts,_ = panel_detection
    
    if panel_pts is None or len(panel_pts) == 0:
        print("No panel found - No calibration posible.")
        return None
        
    img = cv2.imread(image_path,cv2.IMREAD_UNCHANGED)
    if img is None:
        return None

    mask = np.zeros(img.shape[:2], dtype=np.uint8)
    
    # 2. Das schräge Viereck (pts_pan) mit Weiß (255) in die Maske "zeichnen" (füllen)
    cv2.fillPoly(mask, [panel_pts.astype(np.int32)], 255)
    
    _,max_sensor_val = _get_img_datatype(img, messages=True)
    
    #reference_reflectance = mean_gray/max_sensor_val
    dn = np.clip(img.astype(np.float32) - black_level, 0, None)
    dn = apply_vignetting(dn, vig)
    mean_dn = cv2.mean(dn, mask=mask)[0]
    reference_reflectance = mean_dn / (max_sensor_val - black_level)
    print(f"[Radiometry] Reflectance value of calibration image: {reference_reflectance}")
   
    return reference_reflectance


def get_panel_corrections(panel_dir: str, reflectance_dir=None, fallback_refl = 0.75, vig = None):
    panel_value_dict = {}
    channel_count = {}
    reflectance = {}
    panel_irradiance = {}
    
    panel_paths = dir_to_paths(panel_dir)
    
    channel_names = {"Green": "G", "Red": "R", "RedEdge": "RE", "NIR": "NIR", "RGB": "D"}
    fallback_reflectance = {"D": fallback_refl, "G": fallback_refl, "R": fallback_refl, "RE": fallback_refl, "NIR": fallback_refl}

    kwargs = {"executable": exiftool_path} if exiftool_path else {}

    with exiftool.ExifToolHelper(**kwargs) as et:
        for path in panel_paths:
            path_str = str(path)
            channel = channel_from_file(path_str)
            if not channel:
                continue

            channel = channel_names.get(channel, channel)

            metadata = et.get_metadata(path)[0]
            raw_irradiance = metadata.get("XMP:Irradiance")
            black_level = float(metadata.get("XMP:BlackLevel") or 0.0)
            if vig: vignetting = read_vignetting(metadata) 
            else: vignetting = None
      
            
            # Sicher in float umwandeln (falls als str oder None geliefert)
            try:
                irradiance = float(raw_irradiance) if raw_irradiance is not None else None
            except (ValueError, TypeError):
                irradiance = None

            panel_value = extract_panel_values(path_str,black_level=black_level,vig=vignetting)
            if panel_value is None:
                continue

            if isinstance(panel_value, (list, np.ndarray)):
                panel_value = float(np.mean(panel_value))
            else:
                panel_value = float(panel_value)

            if channel not in panel_value_dict:
                channel_count[channel] = 1
                panel_value_dict[channel] = panel_value
                if irradiance is not None:
                    panel_irradiance[channel] = irradiance
            else:
                count = channel_count[channel]
                panel_value_dict[channel] = (panel_value_dict[channel] * count + panel_value) / (count + 1)

                if irradiance is not None:
                    if channel in panel_irradiance:
                        panel_irradiance[channel] = (panel_irradiance[channel] * count + irradiance) / (count + 1)
                    else:
                        panel_irradiance[channel] = irradiance

                channel_count[channel] += 1

    correction = {}

    if reflectance_dir is None:
        reflectance = fallback_reflectance
        for channel, val in panel_value_dict.items():
            ref = reflectance.get(channel, fallback_refl)
            if ref > 0:
                correction[channel] = ref / val
        return correction, panel_irradiance
    else:
        reflectance_df = pd.read_csv(reflectance_dir, names=['wavelength', 'value'])
        cfg = load_config()
        band_data = cfg.get("sensors", {}).get("bands", {})
        
        wavelengths = {}
        for item in band_data:
            name = item.get('name')
            mapped_name = channel_names.get(name, name)
            wavelengths[mapped_name] = item.get('central_wavelength')

        df_sorted = reflectance_df.sort_values('wavelength')
        x_meas = df_sorted['wavelength'].values
        y_meas = df_sorted['value'].values

        for channel, wl in wavelengths.items():
            if wl is not None:
                interpolated_val = np.interp(wl, x_meas, y_meas)
                reflectance[channel] = interpolated_val
            else:
                reflectance[channel] = fallback_reflectance.get(channel, fallback_refl)
            
            if channel in panel_value_dict and reflectance[channel] > 0 and panel_value_dict[channel] > 0:
                correction[channel] = reflectance[channel] / panel_value_dict[channel]
                
        return correction, panel_irradiance
            

def apply_radiometric_correction(
        rgb_dir: str, 
        panel_dirs, 
        ms_dir=None, 
        reflectance_dir = None, 
        sun_sensor=True,
        copy=True,
        calibrate_rgb = False):
    """Apply correction from refernce panel and sun sensor"""

    # Accept a single folder string as well as a list
    if isinstance(panel_dirs, str):
        panel_dirs = [panel_dirs] if panel_dirs else []
    if not panel_dirs:
        raise ValueError("No panel folders given.")
    
    
    panel_corr, panel_irr = get_panel_corrections(panel_dirs[0],reflectance_dir)
    if len(panel_dirs)==2:
        corr2, irr2 = get_panel_corrections(panel_dirs[1],reflectance_dir)
        panel_corr = {k: (panel_corr[k] + corr2[k]) / 2 for k in panel_corr if k in corr2}
        panel_irr = {k: (panel_irr[k] + irr2[k]) / 2 for k in panel_irr if k in irr2}
    
    all_paths, copy_dirs= [], []
    
    if calibrate_rgb and rgb_dir:
        rgb_paths = dir_to_paths(rgb_dir)
        all_paths += rgb_paths
        if copy:
            copy_dirs += [_create_suffix_dir(rgb_dir, "cal", copy)] * len(rgb_paths)
    if ms_dir:
        ms_paths = dir_to_paths(ms_dir)
        all_paths += ms_paths
        if copy:
            copy_dirs += [_create_suffix_dir(ms_dir, "cal", copy)] * len(ms_paths)

    if not all_paths:
        raise ValueError("No images to calibrate.")


    cal_df = pd.DataFrame({"SourceFile": [str(p) for p in all_paths]})
    cal_df["FileName"] = cal_df["SourceFile"].apply(lambda x: Path(x).name)

    cal_df["CopyDir"] = ([str(Path(d) / n) for d, n in zip(copy_dirs, cal_df["FileName"])]
                     if copy else cal_df["SourceFile"])
    cal_df["Channel"]=cal_df["SourceFile"].apply(channel_from_file)
    cal_df["PanelCorrection"]=cal_df["Channel"].map(panel_corr)
    cal_df["PanelIrradiance"]=cal_df["Channel"].map(panel_irr)
    cal_df["Calibration"] = cal_df["PanelCorrection"]

    kwargs = {"executable": exiftool_path} if exiftool_path else {}
    with exiftool.ExifToolHelper(**kwargs) as et:
        
        cal_df = add_tags_to_df(cal_df,"XMP:BlackLevel",et)
        if "BlackLevel" not in cal_df.columns:
            cal_df["BlackLevel"] = 0.0
        cal_df["BlackLevel"] = cal_df["BlackLevel"].fillna(0.0)

        if sun_sensor:
            print("[Radiometry] Get Image Irradiance")    

            cal_df = add_tags_to_df(cal_df,"XMP:Irradiance",et)

            cal_df["MedianIrr"] = cal_df.groupby("Channel")["Irradiance"].transform("median")

            ratio = (cal_df.groupby("Channel")["PanelIrradiance"].first()
                     / cal_df.groupby("Channel")["MedianIrr"].first()).dropna()
            use_panel_irr = (not ratio.empty) and ratio.between(0.8, 1.2).all()
            ref_irr = cal_df["PanelIrradiance"] if use_panel_irr else cal_df["MedianIrr"]
            if not use_panel_irr:
                print("[Radiometry] Panel irradiance does not fit flight irradiance, using flight median.")

            sun_factor = ref_irr / cal_df["Irradiance"]
            # Missing irradiance -> no sun correction instead of NaN
            cal_df["Calibration"] = cal_df["PanelCorrection"] * sun_factor.fillna(1.0)

        # Images of channels without a panel factor cannot be calibrated
        todo = cal_df.dropna(subset=["Calibration"])
        skipped = len(cal_df) - len(todo)
        if skipped:
            print(f"[Radiometry] Skipped {skipped} images without panel factor.")

        print("[Radiometry] Apply and save")
        for row in todo.itertuples():
            _calibrate_and_save_image(row.SourceFile, row.Calibration, row.CopyDir, et, black_level=row.BlackLevel)

    return cal_df


def _calibrate_and_save_image(path, calibration, save_path, et, black_level = 0.0, vig = None):
    """Convert DN to scaled reflectance (uint16) and restore the original metadata."""
    
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None or calibration is None or np.isnan(calibration):
        return None

    if vig: 
        meta = et.get_tags(path, VIGNETTE_TAGS)[0]
        vignetting = read_vignetting(meta)
    else: vignetting = None

    _, max_val = _get_img_datatype(img)
    dn = np.clip(img.astype(np.float32) - black_level, 0, None)
    dn = apply_vignetting(dn,vignetting)
    refl = dn / (max_val - black_level) * calibration
    out = (np.clip(refl, 0, 1.0) * REFLECTANCE_SCALE).astype(np.uint16)

    cv2.imwrite(str(save_path), out)

    _copy_metadata(path, str(save_path), et)  


def _et(et, label, *args):
    """Run one ExifTool command, print label and ExifTool's own message on failure."""
    try:
        return et.execute(*args)
    except Exception as ex:
        print(f"[Radiometry] ExifTool step '{label}' failed: {ex}")
        for attr in ("stdout", "stderr"):
            val = getattr(ex, attr, None)
            if val:
                print(f"   {attr}: {val}")
        return None

def _copy_metadata(src: str, dst: str, et):
    """cv2.imwrite drops EXIF/XMP: copy EXIF, then the complete XMP packet."""
    _et(et, "exif", "-TagsFromFile", src, "-exif:all", "-overwrite_original", dst)

    # XMP packet: let ExifTool write the sidecar file itself (no bytes handling in Python)
    xmp_path = str(Path(dst).with_name(Path(dst).stem + "_tmp.xmp")).replace("\\", "/")
    _et(et, "xmp-extract", "-o", xmp_path, "-xmp", src)
    if Path(xmp_path).is_file():
        _et(et, "xmp-write", "-overwrite_original", f"-xmp<={xmp_path}", dst)
        os.remove(xmp_path)
    else:
        print(f"[Radiometry] No XMP packet extracted from {src}")

    #_et(et, "-overwrite_original", "-XMP:BlackLevel=0", "-XMP:BlackCurrent=0", "-XMP:IsNormalized=1", dst)

def add_tags_to_df(df: pd.DataFrame ,tags: str|list, et):
    if df.empty or not tags:
        return df
    if isinstance(tags, str): tags = [tags]

    result = et.get_tags(df["SourceFile"].tolist(), tags=tags)
    tag_df = pd.DataFrame(result)
    if tag_df.empty:
        return df

    tag_df["FileName"] = tag_df["SourceFile"].apply(lambda x: Path(x).name)
    rename_dict = {t: t.split(":")[-1] for t in tags if t in tag_df.columns}
    tag_df = tag_df.rename(columns=rename_dict)
    clean_tags = list(rename_dict.values())
    if not clean_tags:
        return df
    df = df.merge(tag_df[["FileName"] + clean_tags], on="FileName", how="left")
    for tag in clean_tags:
        df[tag] = pd.to_numeric(df[tag], errors="coerce")
    return df

def _get_img_datatype(img,messages=False):
    img_dtype = img.dtype
    if messages: print(f"[Radiometry] Bild-Datentyp erkannt: {img_dtype}")

    if img_dtype == np.uint8:
        max_sensor_val = 255.0
        if messages: print("[Radiometry] 8-Bit Bild")
    elif img_dtype == np.uint16:
        max_sensor_val = 65535.0
        if messages: print("[Radiometry] 16-Bit Bild")
    else:
        # Fallback, falls OpenCV es z.B. als float eingelesen hat
        max_sensor_val = float(np.max(img))
        if messages: print(f"[Radiometry] Anderer Datentyp, max Wert: {max_sensor_val}")
    return img_dtype, max_sensor_val



def _create_suffix_dir(dir,suffix,copy):
    if copy:
        org_dir_path = Path(dir)
        copy_dir = org_dir_path.parent / f"{org_dir_path.name}_{suffix}"
        copy_dir.mkdir(parents=True, exist_ok=True)
        return copy_dir
    return None


if __name__ == "__main__":
    
    path = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\PANEL\after_DJI_202608261056_021\DJI_20260826105724_0001_MS_G.TIF"
    #print(extract_panel_values(path))
    corr, irr = get_panel_corrections(r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\PANEL\after_DJI_202608261056_021")
    print(corr["G"] * extract_panel_values(path))