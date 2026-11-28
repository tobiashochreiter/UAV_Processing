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

"""
Modul 3: Radiometric Calibration
- Detects panels automatically
- Reads sun sensor data
- Calculates Calibration values per image
"""
cfg = load_config()
exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")

def extract_panel_values(image_path: str):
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
    
    # 3. cv2.mean berechnet automatisch den Durchschnitt aller Pixel, 
    # die innerhalb der weißen Maske liegen!
    # Gibt bei BGR-Bildern ein Tupel zurück: (Mean_Blue, Mean_Green, Mean_Red, 0)
    mean_gray = cv2.mean(img, mask=mask)[0]

    #gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    #mean_gray = cv2.mean(gray, mask=mask)[0]
    _,max_sensor_val = _get_img_datatype(img, messages=True)
    
    reference_reflectance = mean_gray/max_sensor_val
    print(f"[Radiometry] Reflectance value of calibration image: {reference_reflectance}")
   
    return reference_reflectance


def get_panel_corrections(panel_dir: str, reflectance_dir=None, fallback_refl = 0.75):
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
      
            
            # Sicher in float umwandeln (falls als str oder None geliefert)
            try:
                irradiance = float(raw_irradiance) if raw_irradiance is not None else None
            except (ValueError, TypeError):
                irradiance = None

            panel_value = extract_panel_values(path_str)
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
                correction[channel] = val / ref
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
            
            if channel in panel_value_dict and reflectance[channel] > 0:
                correction[channel] = reflectance[channel] / panel_value_dict[channel] 
                
        return correction, panel_irradiance
            

def apply_radiometric_correction(
        rgb_dir: str, 
        panel_dirs: list, 
        ms_dir=None, 
        reflectance_dir = None, 
        sun_sensor=True,
        copy=True):
    """Apply correction from refernce panel and sun sensor"""

    calibration={}
    
    panel_corr, panel_irr = get_panel_corrections(panel_dirs[0],reflectance_dir)
    if len(panel_dirs)==2:
        corr2, irr2 = get_panel_corrections(panel_dirs[1],reflectance_dir)
        panel_corr = {k: (panel_corr[k] + corr2[k]) / 2 for k in panel_corr}
        panel_irr = {k: (panel_irr[k] + irr2[k]) / 2 for k in panel_irr}
    
    all_paths=list()
    copy_dirs=list()
    rgb_paths = dir_to_paths(rgb_dir)

    if "RGB" in panel_corr.keys:
        all_paths += rgb_paths
        if copy:
            copy_dir_rgb = _create_suffix_dir(rgb_dir,"cal",copy)  
            copy_dirs+=[copy_dir_rgb]*len(rgb_paths)
    if ms_dir:
        ms_paths = dir_to_paths(ms_dir)
        all_paths += ms_paths
        if copy:
            copy_dir_ms = _create_suffix_dir(ms_dir,"cal",copy)
            copy_dirs+= [copy_dir_ms]*len(ms_paths)

    calibration = panel_corr

    calibration_df = pd.DataFrame({"SourceFile":all_paths})
    calibration_df["FileName"] = calibration_df["SourceFile"].apply(lambda x: str(x.name))
    calibration_df["SourceFile"]= calibration_df["SourceFile"].astype(str)
    if copy: 
        calibration_df["CopyDir"] = copy_dirs
        calibration_df["CopyDir"] = calibration_df.apply(
            lambda row: str(Path(row["CopyDir"]) / Path(row["SourceFile"]).name), axis=1)
    else: calibration_df["CopyDir"] = str(Path(calibration_df["SourceFile"]))

    calibration_df["Channel"]=calibration_df["SourceFile"].apply(channel_from_file)
    calibration_df["PanelCorrection"]=calibration_df["Channel"].map(panel_corr)
    calibration_df["PanelIrradiance"]=calibration_df["Channel"].map(panel_irr)
    calibration_df["Calibration"] = calibration_df["PanelCorrection"]

    
    if sun_sensor:
        print("[Radiometry] Get Image Irradiance")    
        kwargs = {"executable": exiftool_path} if exiftool_path else {}
        with exiftool.ExifToolHelper(**kwargs) as et:
            img_irr = []
            if 'RGB' in calibration:
                rgb_irr = et.get_tags(rgb_paths,tags=["XMP:Irradiance"])
                img_irr += rgb_irr
            if ms_dir:
                ms_irr = et.get_tags(ms_paths, tags=["XMP:Irradiance"])
                img_irr += ms_irr

        print("add irradiance to df")
        irradiance_df = pd.DataFrame(img_irr)
        irradiance_df['FileName']=irradiance_df["SourceFile"].apply(lambda x: str(Path(x).name))
        calibration_df = pd.merge(calibration_df,irradiance_df[['FileName','XMP:Irradiance']],on='FileName', how = 'left')
        calibration_df = calibration_df.rename(columns={"XMP:Irradiance":"Irradiance"})
        calibration_df["Irradiance"]=calibration_df["Irradiance"].astype("Float32")

        calibration_df["MedianIrr"] = calibration_df.groupby("Channel")["Irradiance"].transform("median")
        calibration_df["PanelIrradiance"] = calibration_df["Channel"].map(panel_irr)

        median_irr = calibration_df[['Channel', 'MedianIrr']].drop_duplicates().reset_index(drop=True)
        median_irr["PanelIrradiance"] = median_irr["Channel"].map(panel_irr)

        irr_tol = [0.8,1.2]
        irr_ratio =  median_irr["PanelIrradiance"]/ median_irr["MedianIrr"]
        irr_ratio = irr_ratio.dropna()
        use_panel_irr = irr_ratio.between(irr_tol[0], irr_tol[1]).all()


        if use_panel_irr:
            calibration_df["Calibration"] = calibration_df["PanelCorrection"]*calibration_df["PanelIrradiance"]/calibration_df["Irradiance"]
        else:
            print('[Radiometry] Panel Irradiance not fitting with flight irradiance... using flight irradiance median instead')
            calibration_df["Calibration"] = calibration_df["PanelCorrection"]*calibration_df["MedianIrr"]/calibration_df["Irradiance"]
    print("[Radiometry] Apply and Save")
    calibration_df.apply(lambda row: _calibrate_and_save_image(row['SourceFile'], row['Calibration'], row['CopyDir']), axis=1)


def _calibrate_and_save_image(path,calibration,save_dir):
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        return None

    img_dtype, max_sensor_val = _get_img_datatype(img)
    img_float = img.astype(np.float32)

    img_calibrated = img_float*calibration
    img_calibrated = np.clip(img_calibrated, 0, max_sensor_val).astype(img_dtype)
    cv2.imwrite(str(save_dir), img_calibrated)                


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
