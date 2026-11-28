from pathlib import Path
from config.handler import update_config_sensor, update_config_path, load_config


def set_config_params(plan: list, expected_bands):
    missions_dict = {}
    sensor_bands_dict = {}

    try:
        import exiftool
        exiftool_path = load_config().get("paths", {}).get("exiftool_path", "")
        kwargs = {"executable": exiftool_path} if exiftool_path else {}
        
        panel_items = [r for r in plan if r.get("role") == "PANEL"]
        # Fallback falls kein Panel im Plan ist: normale Flugbilder nehmen
        search_items = panel_items if panel_items else plan 
        
        with exiftool.ExifToolHelper(**kwargs) as et:
            for r in search_items:
                # Sobald alle 5 Bänder da sind, sofort abbrechen!
                if len(sensor_bands_dict) >= len(expected_bands):
                    break
                    
                src_path = str(r["src"])
                ext = Path(src_path).suffix.lower()
                if ext in [".tif", ".tiff", ".jpg", ".jpeg"]:
                    try:
                        meta = et.get_metadata(src_path)[0]
                        band_name = meta.get("XMP:BandName")
                        
                        # Fallback für RGB (hat im Panel oft kein XMP:BandName, ist aber das .JPG)
                        if not band_name and ext in [".jpg", ".jpeg"]:
                            band_name = "RGB"
                            
                        if band_name and band_name not in sensor_bands_dict:
                            sensor_bands_dict[band_name] = {
                                "name": band_name,
                                "central_wavelength": meta.get("XMP:CentralWavelength"),
                                "fwhm": meta.get("XMP:WavelengthFWHM")
                            }
                    except Exception:
                        continue
    except Exception as e:
        print(f"[Warning] Konnte Wellenlängen nicht via ExifTool auslesen: {e}")

    # Fallback Standard-Bänder falls ExifTool nicht greift
    if not sensor_bands_dict:
        sensor_bands_dict = {
            "RGB": {"name": "RGB", "central_wavelength": None, "fwhm": None},
            "Green": {"name": "Green", "central_wavelength": 560, "fwhm": 16},
            "Red": {"name": "Red", "central_wavelength": 650, "fwhm": 16},
            "RedEdge": {"name": "RedEdge", "central_wavelength": 730, "fwhm": 16},
            "NIR": {"name": "NIR", "central_wavelength": 860, "fwhm": 26},
        }

    for r in plan:
        mission = r["mission"]
        flight = r["flight"]
        role = r["role"]
        dst_path = r["dst"]
        
        if mission not in missions_dict:
            missions_dict[mission] = {"flights": {}}
            
        if flight not in missions_dict[mission]["flights"]:
            missions_dict[mission]["flights"][flight] = {}
            
        flight_entry = missions_dict[mission]["flights"][flight]
        
        # Verzeichnisse erfassen
        if role in ["RGB", "MS", "RTK"]:
            flight_entry[f"{role.lower()}_dir"] = str(dst_path.parent)
        elif role == "PANEL":
            if "panels" not in flight_entry:
                flight_entry["panels"] = []
            panel_path = str(dst_path.parent)
            if panel_path not in flight_entry["panels"]:
                flight_entry["panels"].append(panel_path)

    update_config_path("missions", missions_dict)

    # Sensor- und Band-Informationen in Config speichern
    sensors_config = {
        "default_sensor": "DJI_M3M",
        "bands": list(sensor_bands_dict.values())
    }
    update_config_sensor(sensors_config)