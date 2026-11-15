"""
Modul 2: Automatisierte PPK-Nachberechnung (RTKlib)
- Steuert RTKlib (rnx2rtkp) per Subprocess an
- Verrechnet Drohnen-OBS-Daten mit Basisstation/EPOS-RINEX
- Aktualisiert die Bild-Georeferenzierung
"""
import cmd
import os
import math
import numpy as np
import pandas as pd
from pathlib import Path
import subprocess
from scipy.interpolate import interp1d
from config.handler import update_config_path
from utils.geodesy import geodetic_distance, add_offset_to_geodetic
from core.ppk.file_reader import read_mrk_file, read_pos_file


def run_ppk_processing(
    rnx2rtkp_path: str,
    obs_file: str, 
    nav_file: str, 
    base_file: str, 
    out_dir: str = None,
    mode: int = 2,          # 0: Single, 1: DGPS, 2: Kinematic (Default for UAV)
    soltype: int = 0,       # 0: Forward, 1: Backward, 2: Combined
    nf: int = 2,            # Number of frequencies (2 = L1+L2)
    elmask: float = 15.0,   # Elevation mask in degrees
    base_coords: tuple = None, #(lat, lon, height) of base station
    staff_height_offset: float = 0.0, #offset of base station staff
    antenna_height_offset: float = 0.134 # offset of antenna of GNSS reciever


) -> str:
    """
    Starts the RTKlib PPK post-processing for UAV flight data.

    Args:
        obs_file (str): Path to rover observation file (.obs / .26O)
        nav_file (str): Path to navigation file (.nav / .26N)
        base_file (str): Path to base station observation file (Base .obs)
        out_dir (str): Target directory for the generated .pos file (optional)
        mode (int): Positioning mode (default: 2 - Kinematic)
        soltype (int): Solution type (default: 0 - Forward)
        nf (int): Number of frequencies (default: 2)
        elmask (float): Elevation mask in degrees (default: 15.0)
        base_coords (tuple): Optional fixed base station coordinates (lat, lon, height)
        base_height_offset (float): Optional height offset for the base station in meters (default: 0.0)

    Returns:
        str: Absolute path to the created .pos result file
    """
    print("[PPK] Starting RTKlib PPK post-processing...")

    obs_path = Path(obs_file)
    nav_path = Path(nav_file)
    base_path = Path(base_file)

    # Validate file existence
    for file_p, name in [(obs_path, "Rover OBS"), (nav_path, "Navigation"), (base_path, "Base OBS")]:
        if not file_p.exists():
            raise FileNotFoundError(f"[PPK Error] {name} file not found: {file_p}")

    # Define target path for the .pos file
    if out_dir:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        pos_file = out_path / f"{obs_path.stem}_ppk.pos"
    else:
        pos_file = obs_path.with_suffix(".pos")

    update_config_path("last_pos_file", str(pos_file))


    # --- Basis-Befehl mit Kern-Parametern zusammenstellen ---

    cmd = [
        str(rnx2rtkp_path),
        "-p", str(mode),            # Positioning mode
        "-m", str(elmask),          # Elevationsmaske
        "-f", str(nf),              # Anzahl Frequenzen (L1/L2)
        "-o", str(pos_file)         # Output .pos Datei
    ]

    # --- Solution Type mappen (Forward / Backward / Combined) ---
    if soltype == 1:
        cmd.append("-b")  # Backward
    elif soltype == 2:
        cmd.append("-c")  # Combined (Forward + Backward)
    # soltype == 0 (Forward) ist Standard und braucht kein extra Flag

    # --- Festpunkt (Base Station) erzwingen, falls übergeben ---
    if base_coords:
        lat, lon, h = base_coords
        cmd.extend(["-l", str(lat), str(lon), str(h+staff_height_offset+antenna_height_offset)])
        print(f"[PPK] Festpunkt erzwungen via -l: Lat={lat}, Lon={lon}, H={h}m")
    else:
        print("[PPK] Nutze Basis-Koordinaten aus dem RINEX-Header.")
    
    # Eingabedateien am Ende anhängen (WICHTIG: Rover, Base, Nav)
    cmd.extend([
        str(obs_path),
        str(base_path),
        str(nav_path)
    ])

    print(f"[PPK] Executing command: {' '.join(cmd)}")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        
        # Debug-Ausgaben ausgeben, damit wir sehen, was RTKLIB meldet
        print(f"[PPK Debug] STDOUT:\n{result.stdout}")
        print(f"[PPK Debug] STDERR:\n{result.stderr}")

        if pos_file.exists() and pos_file.stat().st_size > 0:
            print(f"[PPK] Success! .pos file generated at: {pos_file}")
            return str(pos_file)
        else:
            raise RuntimeError(
                f"[PPK Error] rnx2rtkp finished, but .pos file is missing or empty.\n"
                f"STDOUT: {result.stdout}\n"
                f"STDERR: {result.stderr}"
            )

    except subprocess.CalledProcessError as e:
        print(f"[PPK Error] Subprocess failed with exit code {e.returncode}")
        print(f"STDOUT: {e.stdout}")
        print(f"STDERR: {e.stderr}")
        raise RuntimeError(f"RTKLIB execution failed: {e.stderr}")



def interpolate_ppk_to_mrk(pos_file_path: str, mrk_file_path: str, interp_mode: str = "linear") -> pd.DataFrame:
    """Reading pos and mrk files and interpolating the PPK positions to the marker timestamps
    Args:
        pos_file_path (str): Path to the .pos file generated by RTKlib
        mrk_file_path (str): Path to the .mrk file containing marker timestamps
        interp_mode (str): Interpolation method ("linear", "nearest", "cubic", etc.)
    """
    
    pos_df = read_pos_file(pos_file_path)

    f_lat = interp1d(pos_df['GPST_sec'],pos_df['latitude(deg)'], kind=interp_mode,fill_value="extrapolate")
    f_lon = interp1d(pos_df['GPST_sec'],pos_df['longitude(deg)'], kind=interp_mode,fill_value="extrapolate")
    f_height = interp1d(pos_df['GPST_sec'],pos_df['height(m)'], kind=interp_mode,fill_value="extrapolate")

    df_mrk = read_mrk_file(mrk_file_path)
    df_mrk['lat_interp'] = f_lat(df_mrk['gps_sec'])
    df_mrk['lon_interp'] = f_lon(df_mrk['gps_sec'])
    df_mrk['height_interp'] = f_height(df_mrk['gps_sec'])

    df_ppk = df_mrk.copy()
    df_ppk[["lat_ppk", "lon_ppk", "height_ppk"]] = df_ppk.apply(
        lambda row: add_offset_to_geodetic(
            row["lat_interp"],
            row["lon_interp"],
            row["height_interp"],
            offset_north_m=row.get("offset_n", 0) / 1000.0,  # from mm to m!
            offset_east_m=row.get("offset_e", 0) / 1000.0,
            offset_down_m=row.get("offset_v", 0) / 1000.0,
        ),
        axis=1,
        result_type="expand",  # <--- Das ist der wichtigste Trick!
    )
    #Removal of interp columns
    df_ppk = df_ppk.drop(columns=['lat_interp', 'lon_interp', 'height_interp'])

    #Calculate the distance between the original and PPK coordinates
    df_ppk['corr (m)'] = df_ppk.apply(
        lambda row: geodetic_distance(
            row["lat"],
            row["lon"],
            row["lat_ppk"],
            row["lon_ppk"],
            row["ellh"],
            row["height_ppk"],
        ),
        axis=1,
    )
    mean_corr = df_ppk['corr (m)'].mean()
    std_corr = df_ppk['corr (m)'].std()

    #save the interpolated dataframe to a new CSV file
    interp_file_path = Path(pos_file_path).with_suffix('.csv')
    df_ppk.to_csv(interp_file_path, index=False)

    return interp_file_path, mean_corr, std_corr
