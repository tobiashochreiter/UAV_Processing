"""
Modul 2: Automatisierte PPK-Nachberechnung (RTKlib)
- Steuert RTKlib (rnx2rtkp) per Subprocess an
- Verrechnet Drohnen-OBS-Daten mit Basisstation/EPOS-RINEX
- Aktualisiert die Bild-Georeferenzierung
"""
import cmd
import os
import math
from pathlib import Path
import subprocess
import pyrtklib
from config.handler import update_config_path
from utils.geodesy import geodetic_to_ecef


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
    ionoopt: int = 1,       # Ionosphere correction (1 = Broadcast)
    tropopt: int = 1,        # Troposphere correction (1 = Saastamoinen)
    base_coords: tuple = None #(lat, lon, height) of base station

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
        ionoopt (int): Ionospheric correction model (default: 1)
        tropopt (int): Tropospheric correction model (default: 1)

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
        cmd.extend(["-l", str(lat), str(lon), str(h)])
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
