"""
Modul 2: Automatisierte PPK-Nachberechnung (RTKlib)
- Steuert RTKlib (rnx2rtkp) per Subprocess an
- Verrechnet Drohnen-OBS-Daten mit Basisstation/EPOS-RINEX
- Aktualisiert die Bild-Georeferenzierung
"""
import os
from pathlib import Path
import pyrtklib


def run_ppk_processing(
    obs_file: str, 
    nav_file: str, 
    base_file: str, 
    out_dir: str = None,
    mode: int = 2,          # 0: Single, 1: DGPS, 2: Kinematic (Default for UAV)
    soltype: int = 0,       # 0: Forward, 1: Backward, 2: Combined
    nf: int = 2,            # Number of frequencies (2 = L1+L2)
    elmask: float = 15.0,   # Elevation mask in degrees
    ionoopt: int = 1,       # Ionosphere correction (1 = Broadcast)
    tropopt: int = 1        # Troposphere correction (1 = Saastamoinen)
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

    # --- Configure RTKLIB Options ---
    opts = pyrtklib.default_options()
    opts.mode = mode
    opts.soltype = soltype
    opts.nf = nf
    opts.elmask = elmask
    opts.ionoopt = ionoopt
    opts.tropopt = tropopt

    print(f"[PPK] Processing Rover: {obs_path.name}")
    print(f"[PPK] Base Station: {base_path.name}")
    print(f"[PPK] Target Position File: {pos_file}")

    try:
        result = pyrtklib.rtkpos(
            str(obs_path), 
            str(base_path), 
            str(nav_path), 
            opts, 
            str(pos_file)
        )

        if pos_file.exists():
            print(f"[PPK] Success! .pos file generated at: {pos_file}")
            return str(pos_file)
        else:
            raise RuntimeError(f"[PPK Error] RTKLIB executed, but .pos file was not created. Code: {result}")

    except Exception as e:
        print(f"[PPK Error] Error during pyrtklib execution: {e}")
        raise e
