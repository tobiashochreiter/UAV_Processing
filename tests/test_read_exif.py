
import exiftool
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.handler import load_config






cfg = load_config()
exiftool_path = cfg.get("paths", {}).get("exiftool_path", "")

test_metadata = list()
source_path = "C:/Users/tobia/Desktop/Uni/Masterarbeit/Testflug/Doesen_raw_images/DJI_202608261030_020_Doesen-M3multispectral02"
images_names = [
    "DJI_20260826103450_0001_MS_G.TIF"]
    #,"DJI_20260826103451_0002_MS_G.TIF","DJI_20260826103451_0002_MS_R.TIF",
    # "DJI_20260826103451_0002_MS_RE.TIF","DJI_20260826103451_0002_MS_NIR.TIF"]
for image_name in images_names:
  with exiftool.ExifToolHelper(executable=exiftool_path) as et:
    metadata = et.get_metadata(f"{source_path}/{image_name}")
    test_metadata.append(metadata[0])


"""
fields_to_print = {
    "Dateiname": ["File:FileName", ""],
    "Aufnahmezeit (UTC)": ["XMP:UTCAtExposure", ""],
    "GPS-Status": ["XMP:GpsStatus", ""],
    "Breitengrad": ["XMP:GPSLatitude", "°"],
    "Längengrad": ["XMP:GPSLongitude", "°"],
    "Absolute Höhe": ["XMP:AbsoluteAltitude", "m"],
    "Relative Höhe": ["XMP:RelativeAltitude", "m"],
    "Drohnen-Roll": ["XMP:FlightRollDegree", "°"],
    "Drohnen-Pitch": ["XMP:FlightPitchDegree", "°"],
    "Drohnen-Yaw": ["XMP:FlightYawDegree", "°"],
    "Gimbal-Roll": ["XMP:GimbalRollDegree", "°"],
    "Gimbal-Pitch": ["XMP:GimbalPitchDegree", "°"],
    "Gimbal-Yaw": ["XMP:GimbalYawDegree", "°"],    
}

print("\n--- Auswertung der Bild-Metadaten (Mehrere Bilder) ---")

# 1. Überschriftzeile drucken (Dateinamen bzw. kurze Indizes für die Spalten)
header_str = f"{'Metadaten-Feld':<22}"
for i in range(len(test_metadata)):
  header_str += f" | Bild {i+1:<18}"
print(header_str)
print("-" * len(header_str))

# 2. Über jedes Feld (Zeile) loopen
for description, info_list in fields_to_print.items():
  key = info_list[0]
  unit = info_list[1]

  # Zeile mit der Beschreibung beginnen
  row_str = f"{description:<22}"

  # 3. Über jedes einzelne Bild loopen und den Wert in eine Spalte schreiben
  for meta_dict in test_metadata:
    value = meta_dict.get(key, "N/A")

    # Wert mit Einheit formatieren, falls vorhanden
    if value != "N/A" and unit:
      val_str = f"{value}{unit}"
    else:
      val_str = str(value)

    # Text auf eine feste Spaltenbreite kürzen/auffüllen (z.B. 20 Zeichen)
    row_str += f" | {val_str:<18}"

  print(row_str)
  """

print(test_metadata)