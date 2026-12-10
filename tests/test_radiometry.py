import sys
import cv2
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from core.radiometry.main import detect_reflectance_panel
from config.handler import load_config
import numpy as np, exiftool
from core.radiometry.vignetting import *
import exiftool
from core.radiometry.main import REFLECTANCE_SCALE, apply_radiometric_correction
from utils.file_handler import channel_from_file, dir_to_paths

cfg = load_config() 
exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")
kwargs = {"executable": exiftool_path} if exiftool_path else {}

def plot_panel_pos(image_path: str):
    """
    Plottet das Originalbild mit markierter Reflexionstafel. 
    Skaliert das Anzeigefenster automatisch, falls das Bild zu groß für den Bildschirm ist.
    """
    refl_panel =  detect_reflectance_panel(image_path)
    if not refl_panel:
        print(f"[Plot] Keine Panel-Daten zum Plotten vorhanden für {image_path}")
        return

    # Originalbild einlesen
    img = cv2.imread(image_path)
    if img is None:
        print(f"[Plot] Fehler beim Laden des Originalbildes: {image_path}")
        return

    # Koordinaten und Methode aus dem Dictionary auslesen
    x, y, w, h = refl_panel["bbox"]
    center = refl_panel["center"]
    method = refl_panel.get("method", "unknown")

    # 1. Bounding Box und Zentrum auf das Originalbild zeichnen
    cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 0), 3)
    cv2.circle(img, center, 6, (0, 0, 255), -1)
    label = f"Panel ({method})"
    cv2.putText(img, label, (x, max(30, y - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    # 2. Für die Anzeige: Prüfen, ob das Bild größer als z.B. 1280x720 ist, und ggf. skalieren
    h_orig, w_orig = img.shape[:2]
    max_w, max_h = 1280, 720
    
    if w_orig > max_w or h_orig > max_h:
        # Skalierungsfaktor berechnen
        scale = min(max_w / w_orig, max_h / h_orig)
        new_w = int(w_orig * scale)
        new_h = int(h_orig * scale)
        img_display = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
        print(f"[Plot] Bild für die Anzeige von {w_orig}x{h_orig} auf {new_w}x{new_h} skaliert.")
    else:
        img_display = img

    # 3. Fenster vorbereiten und anzeigen (mit fixer Größe, damit OpenCV es nicht abschneidet)
    window_title = f"Originalbild mit Panel - {Path(image_path).name}"
    cv2.namedWindow(window_title, cv2.WINDOW_NORMAL)
    cv2.imshow(window_title, img_display)
    
    print(f"[Plot] Zeige Gesamtbild an. Drücke eine beliebige Taste im Bildfenster, um fortzufahren...")
    cv2.waitKey(0)
    cv2.destroyAllWindows()



KEEP_TAGS = ["XMP:BandName", "XMP:CaptureUUID", "XMP:CentralWavelength",
             "XMP:RigCameraIndex", "EXIF:GPSLatitude"]


def check_pair(orig: str, cal: str, et, expected_refl: float = 0.75, panel: bool = False):
    """Compare an original image with its calibrated copy and print the results."""
    ch = channel_from_file(orig)
    print(f"\n=== {ch}: {orig.split('/')[-1].split(chr(92))[-1]} ===")

    # 1) metadata preserved
    mo, mc = et.get_tags(orig, KEEP_TAGS)[0], et.get_tags(cal, KEEP_TAGS)[0]
    for t in KEEP_TAGS:
        ok = mo.get(t) == mc.get(t) if "GPS" not in t else abs(float(mo[t]) - float(mc[t])) < 1e-6
        print(f"  {'OK ' if ok else 'FAIL'} {t}: {mo.get(t)} -> {mc.get(t)}")
    m = et.get_tags(cal, ["XMP:BlackLevel", "XMP:IsNormalized"])[0]
    print(f"  BlackLevel={m.get('XMP:BlackLevel')} (want 0), IsNormalized={m.get('XMP:IsNormalized')} (want 1)")

    # 2) dtype and range
    img_o = cv2.imread(orig, cv2.IMREAD_UNCHANGED)
    img_c = cv2.imread(cal, cv2.IMREAD_UNCHANGED)
    print(f"  dtype {img_c.dtype} (want uint16), shape equal: {img_o.shape == img_c.shape}")
    print(f"  orig  min/p1/median/p99/max: {np.percentile(img_o, [0, 1, 50, 99, 100]).astype(int)}")
    print(f"  cal   min/p1/median/p99/max: {np.percentile(img_c, [0, 1, 50, 99, 100]).astype(int)}")
    sat = float((img_c >= 65535).mean()) * 100
    print(f"  saturated pixels in cal: {sat:.3f} % (should be small)")

    # 3) panel reflectance in the calibrated image (only for panel images)
    if panel:
        det = detect_reflectance_panel(cal)
        if det is None:
            print("  panel not detected in calibrated image")
            return
        mask = np.zeros(img_c.shape[:2], np.uint8)
        cv2.fillPoly(mask, [det[0].astype(np.int32)], 255)
        refl = cv2.mean(img_c, mask=mask)[0] / REFLECTANCE_SCALE
        print(f"  panel reflectance: {refl:.3f} (expected about {expected_refl})")

def run_rad_check(orig_dir: str, cal_dir: str, panel: bool = False, n: int = 4):
    """Check the first n image pairs of a folder."""
    with exiftool.ExifToolHelper(**kwargs) as et:
        for c in dir_to_paths(cal_dir)[:n]:
            p = str(Path(orig_dir) / c.name)
            check_pair(str(p), c, et, panel=panel)


def check_vignetting(path):
    with exiftool.ExifToolHelper(executable=r".\bin\exiftool\exiftool.exe") as et:
        meta = et.get_tags(path, VIGNETTE_TAGS + ["XMP:BlackLevel"])[0]
    vig = read_vignetting(meta)
    img = np.clip(cv2.imread(path, -1).astype(np.float32) - float(meta["XMP:BlackLevel"]), 0, None)

    print("raw      ", np.round(radial_profile(img, vig[1])))
    for mode in ("multiply", "divide"):
        print(mode.ljust(9), np.round(radial_profile(apply_vignetting(img, vig, mode), vig[1])))

#path = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\PANEL\after_DJI_202608261056_021\DJI_20260826105724_0001_D.JPG"
#plot_panel_pos(path,test_panel)

if __name__ == "__main__":

    vig_path = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\MS_cal\DJI_20260826103532_0022_MS_NIR.TIF"
    check_vignetting(vig_path)
    #with exiftool.ExifToolHelper(executable=r".\bin\exiftool\exiftool.exe") as et:
        #meta = et.get_tags(vig_path, VIGNETTE_TAGS)[0]
    #print(meta["XMP:VignettingPolynomial"], type(meta["XMP:VignettingPolynomial"]))
    #print(read_vignetting(meta))




    #test_img = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\MS\DJI_20260826103450_0001_MS_G.TIF"
    test_panel = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\PANEL\after_DJI_202608261056_021\DJI_20260826105727_0002_MS_G.TIF"
    flight_dir = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02"
    #apply_radiometric_correction('', f"{flight_dir}/PANEL/after_DJI_202608261056_021",ms_dir=f"{flight_dir}/PANEL/after_DJI_202608261056_021",sun_sensor=True,copy=True)
    plot_panel_pos(test_panel)
    
    
    #orig =f"{flight_dir}/PANEL/after_DJI_202608261056_021"
    #calib = f"{flight_dir}/PANEL/after_DJI_202608261056_021_cal"
    #print(calib)
    #run_rad_check(orig,calib,panel=True)
    #run_rad_check(f"{flight_dir}/MS", f"{flight_dir}/MS_cal", panel=True)
    
    """img_path = Path(test_img)
    panel_path = Path(test_panel)

    with exiftool.ExifToolHelper(**kwargs) as et:
        metadata_img = et.get_metadata(img_path)[0]
        img_irradiance = metadata_img.get("XMP:Irradiance")
        img_exposure_time = metadata_img.get("XMP:ExposureTime")
        metadata_panel = et.get_metadata(panel_path)[0]
        panel_irradiance = metadata_panel.get("XMP:Irradiance")
        panel_exposure_time = metadata_panel.get("XMP:ExposureTime")
        print(f"Irradiance:\n[IMG]:   {img_irradiance}\n[PANEL]: {panel_irradiance}")
        print(f"Exposure Time:\n[IMG]:   {img_exposure_time}\n[PANEL]: {panel_exposure_time}")"""
    #img_org=r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\MS\DJI_20260826103450_0001_MS_G.TIF"
    #img_cal=r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\MS_cal\DJI_20260826103450_0001_MS_G.TIF"
    """with exiftool.ExifToolHelper(**kwargs) as et:
        metadata_org = et.get_metadata(img_org)[0]
        metadata_cal = et.get_metadata(img_cal)[0]
    print(f"---ORIGINAL---\n{metadata_org}\n---CALIBRATED---\n{metadata_cal}")"""


 



