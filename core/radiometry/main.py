import cv2
import numpy as np
import pandas as pd
from pathlib import Path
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
        
    img = cv2.imread(image_path)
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

    img_dtype = img.dtype
    print(f"[Radiometry] Bild-Datentyp erkannt: {img_dtype}")
    
    # 2. MAXIMALEN WERT (Bit-Tiefe) FESTLEGEN
    if img_dtype == np.uint8:
        max_sensor_val = 255.0
        print("[Radiometry] 8-Bit Bild")
    elif img_dtype == np.uint16:
        max_sensor_val = 65535.0
        print("[Radiometry] 16-Bit Bild")
    else:
        # Fallback, falls OpenCV es z.B. als float eingelesen hat
        max_sensor_val = float(np.max(img))
        print(f"[Radiometry] Anderer Datentyp, max Wert: {max_sensor_val}")
    
    reference_reflectance = mean_gray/max_sensor_val
    print(f"[Radiometry] Reflectance value of calibration image: {reference_reflectance}")
   
    return reference_reflectance


def get_panel_corrections(panel_dir: str, reflectance_dir=None, fallback_refl = 0.75):
    panel_value_dict = {}
    channel_count = {}
    reflectance = {}
    panel_irradiance = {}
    
    panel_dir_path = Path(panel_dir).resolve()
    valid_extensions = {".jpg", ".jpeg", ".tif", ".tiff", ".JPG", ".TIF", ".TIFF"}
    panel_paths = [p for p in panel_dir_path.iterdir() if p.suffix in valid_extensions]
    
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
                correction[channel] = panel_value_dict[channel] / reflectance[channel]
                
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
    
    corr, irr = get_panel_corrections(panel_dirs[0],reflectance_dir)
    if len(panel_dirs)==2:
        corr2, irr2 = get_panel_corrections(panel_dirs[1],reflectance_dir)
        corr = {k: (corr[k] + corr2[k]) / 2 for k in corr}
        irr = {k: (irr[k] + irr2[k]) / 2 for k in irr}

    rgb_paths = dir_to_paths(rgb_dir)

    if sun_sensor ==True:
        for k in corr:
            calibration[k]=irr[k]*corr[k]
    else:
        calibration = corr

    kwargs = {"executable": exiftool_path} if exiftool_path else {}
    with exiftool.ExifToolHelper(**kwargs) as et: 
        if "RGB" in calibration:
            copy_dir_rgb = _create_suffix_dir(rgb_dir,"cal",copy)    
            for path in rgb_paths:
                corrected_img = _calibrate_image(path,calibration,et,sun_sensor)
                _save_cal_image(path, corrected_img,copy_dir_rgb)

        if ms_dir:
            copy_dir_ms = _create_suffix_dir(ms_dir,"cal",copy)   
            ms_paths = dir_to_paths(ms_dir)
            for path in ms_paths:
                corrected_img =_calibrate_image(path,calibration,et,sun_sensor)
                _save_cal_image(path, corrected_img, copy_dir_ms)
        

    return
                

def _calibrate_image(path,calibration,et,sun_sensor):
    meta = et.get_metadata(path)[0]
    channel = channel_from_file(str(path))

    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        return None

    img_float = img.astype(np.float32)
    if sun_sensor:
        raw_img_irr = meta.get("XMP:Irradiance")
        try:
            img_irr = float(raw_img_irr) if raw_img_irr is not None else None
        except (ValueError, TypeError):
            img_irr = None

        if img_irr is None or img_irr == 0.0 or np.isnan(img_irr):
            print(f"[Radiometry] Warnung: Ungültige Irradiance in {Path(path).name}, überspringe.")
            return None
        img_calibrated = img_float*calibration[channel]/img_irr

    else:
        img_calibrated = img_float*calibration[channel]
    corrected_img = np.clip(img_calibrated, 0, 255).astype(np.uint8)
    return corrected_img


def _create_suffix_dir(dir,suffix,copy):
    if copy:
        org_dir_path = Path(dir)
        copy_dir = org_dir_path.parent / f"{org_dir_path.name}_{suffix}"
        copy_dir.mkdir(parents=True, exist_ok=True)
        return copy_dir
    return None

def _save_cal_image(path, image, copy_dir=None):
    if copy_dir:
        org_path = Path(path)
        save_dir = copy_dir / org_path.name
        cv2.imwrite(str(save_dir), image)
    else:
        cv2.imwrite(path, image)