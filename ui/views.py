# -*- coding: utf-8 -*-
"""
Hauptansichten / Tabs der Streamlit App
"""
import sys
import subprocess
from pathlib import Path
import streamlit as st

# --- WICHTIG: Pfad-Hack damit 'core' sicher gefunden wird ---
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ui.components import open_folder_dialog, open_file_dialog

from core.precheck.main import run_full_precheck  
from core.precheck.file_sorter import execute_m3m_copy
from core.ppk.main import run_ppk_processing, interpolate_ppk_to_mrk
from core.ppk.geotagging import update_geotags
from core.radiometry.main import apply_radiometric_correction
from config.handler import load_config
from utils.file_handler import find_file



def render_precheck_tab():
    """Vollständige Precheck- und Dateisortier-Ansicht im ersten Tab."""
    st.header("1. Metadaten & Precheck")
    st.write("Prüfen Sie hier die Rohdaten, RTK-Tags und Reflexionspanels Ihrer DJI Mavic 3M Befliegung.")

# --- Session State initialisieren ---
    if "raw_dir" not in st.session_state:
        st.session_state["raw_dir"] = r"C:/"
    if "out_dir" not in st.session_state:
        st.session_state["out_dir"] = r"C:/"

    # --- Eingabefelder mit direktem Key-Binding ---
    col1, col2 = st.columns(2)
    
    with col1:
        # 1. Button steht OBERHALB des Textfelds
        if st.button("📁 RAW-Ordner durchsuchen...", key="btn_raw"):
            selected_folder = open_folder_dialog()
            if selected_folder:
                st.session_state["raw_dir"] = selected_folder
                st.rerun()
                
        # 2. Textfeld nutzt denselben Key -> Wert wird automatisch übernommen und ist manuell editierbar
        raw_dir = st.text_input("Quellverzeichnis (RAW-Ordner)", key="raw_dir")

    with col2:
        if st.button("📁 Ziel-Ordner durchsuchen...", key="btn_out"):
            selected_folder = open_folder_dialog()
            if selected_folder:
                st.session_state["out_dir"] = selected_folder
                st.rerun()
                
        out_dir = st.text_input("Zielverzeichnis (Master-Projekt)", key="out_dir")

    with st.expander("⚙️ Erweiterte Einstellungen"):
        panel_window = st.number_input("Panel-Zeitfenster (Minuten)", value=5.0)
        copy_pos = st.checkbox("Vorherige .pos-Ergebnisse mitkopieren", value=False)

    st.markdown("---")

    # Zugriff auf die Pfade für den späteren Precheck-Aufruf:
    raw_dir = st.session_state["raw_dir"]
    out_dir = st.session_state["out_dir"]

    # ==========================================
    # SCHRITT 1: Die Analyse / Der Precheck
    # ==========================================
    if st.button("1. Precheck & Analyse starten", type="primary"):
        with st.spinner("Scanne Ordner, prüfe RTK/MRK und matche Reflexionspanels..."):
            st.session_state["precheck_data"] = run_full_precheck(
                raw_dir_str=raw_dir,
                out_dir_str=out_dir,
                panel_window_min=panel_window,
                copy_previous_pos=copy_pos
            )

    # ==========================================
    # SCHRITT 2: Ergebnisse anzeigen & Freigabe
    # ==========================================
    if "precheck_data" in st.session_state:
        data = st.session_state["precheck_data"]

        if data["status"] == "ERROR":
            st.error(data["message"])
        else:
            st.success("Analyse erfolgreich abgeschlossen!")

            m1, m2, m3 = st.columns(3)
            m1.metric("Zu kopierende Dateien", data["total_files"])
            m2.metric("Gesamtvolumen", f"{data['total_size_bytes'] / (1024**3):.2f} GB")
            m3.metric("Gefundene Warnungen", len(data["warnings"]))

            if data["warnings"]:
                with st.expander("⚠️ Details zu den Warnungen anzeigen", expanded=True):
                    for w in data["warnings"]:
                        st.warning(f"• {w}")

            with st.expander("Vollständigen Text-Report einsehen"):
                st.code("\n".join(data["report_lines"]), language="text")

            st.markdown("---")

            if not data["enough_space"]:
                st.error("🚨 Achtung: Auf dem Ziellaufwerk ist nicht genügend Speicherplatz frei!")
            
            if st.button("2. Dateien jetzt sortieren & in Master-Struktur kopieren", type="primary"):
                if data["enough_space"]:
                    with st.spinner("Kopiere Rohdaten sicher (mit Integritätsprüfung)..."):
                        plan = data["file_sorter"]["plan"]
                        copy_res = execute_m3m_copy(plan, out_dir)

                    if copy_res["errors"] == 0:
                        st.success(f"🎉 Alle Dateien erfolgreich sortiert! ({copy_res['copied']} kopiert, {copy_res['exists']} waren bereits vorhanden)")
                    else:
                        st.warning(f"Kopiervorgang beendet, aber es gab {copy_res['errors']} Fehler. Bitte Logs im Ordner prüfen: {copy_res['logdir']}")



def render_ppk_tab():
    """Renders the PPK processing tab with configuration options and explorer file selection."""
    st.header("2. Pipeline Processing & PPK")
    st.write("Perform precise GNSS post-processing (PPK) for your UAV flight data using RTKLIB.")

    cfg = load_config()
    missions = cfg.get("paths", {}).get("missions", {})
    rtk_dir = ""
    rgb_dir = ""
    ms_dir = ""
    ppk_path = ""

    if not missions:
        st.warning(
            "No missions found, execute file sorter first!"
        )
    else:
        col_set_mission = st.columns(1)
        with col_set_mission[0]:
            # 1. Mission auswählen
            mission_names = list(missions.keys())
            selected_mission = st.selectbox(
                label="Selet a Mission:",
                options=mission_names,
                key="mission_selectbox",
            )

            if selected_mission:
                # 2. Flüge der gewählten Mission auslesen
                mission_data = missions[selected_mission]
                flights_dict = mission_data.get("flights", {})

                if not flights_dict:
                    st.error(f"No flights for mission '{selected_mission}' found.")
                else:
                    flight_names = list(flights_dict.keys())

                    # Flug-Auswahl (selectbox)
                    selected_flight = st.selectbox(
                        label="Select a flight",
                        options=flight_names,
                        key="flight_selectbox",
                    )

                    if selected_flight:
                        # Die spezifischen Pfade für diesen konkreten Flug holen
                        flight_paths = flights_dict[selected_flight]

                        rgb_dir = flight_paths.get("rgb_dir", "")
                        ms_dir = flight_paths.get("ms_dir", "")
                        rtk_dir = flight_paths.get("rtk_dir", "")


    # --- Session State Initialization for PPK ---

    #default_out_dir = cfg.get("paths", {}).get("out_dir", "")
    
    
    default_rtk_folder= rtk_dir
    default_obs_file = find_file(rtk_dir,'.obs')[0]


    rnx2rtkp_path = cfg.get("paths", {}).get("rtklib_path", "")
    


    if "ppk_obs" not in st.session_state:
        st.session_state["ppk_obs"] = str(default_obs_file)
    if "ppk_nav" not in st.session_state:
        st.session_state["ppk_nav"] = ""
    if "ppk_base" not in st.session_state:
        st.session_state["ppk_base"] = ""
    if "ppk_out" not in st.session_state:
        st.session_state["ppk_out"] = str(default_rtk_folder)

    # --- Input Fields with Explorer Buttons ---
    col1, col2 = st.columns(2)


    with col1:
        # 1. Rover OBS File
        if st.button("📁 Browse Rover OBS (.obs)", key="btn_ppk_obs"):
            file_path = open_file_dialog()
            if file_path:
                st.session_state["ppk_obs"] = file_path
                st.rerun()
        obs_input = st.text_input("Rover Observation File (.obs)", key="ppk_obs")

        # 2. Navigation File
        if st.button("📁 Browse Navigation File (.nav)", key="btn_ppk_nav"):
            file_path = open_file_dialog()
            if file_path:
                st.session_state["ppk_nav"] = file_path
                st.rerun()
        nav_input = st.text_input("Navigation File (.nav)", key="ppk_nav")

    with col2:
        # 3. Base Station OBS File
        if st.button("📁 Browse Base OBS File", key="btn_ppk_base"):
            file_path = open_file_dialog()
            if file_path:
                st.session_state["ppk_base"] = file_path
                st.rerun()
        base_input = st.text_input("Base Station Observation File", key="ppk_base")

        # 4. Output Directory (Folder Dialog)
        if st.button("📁 Browse Output Directory", key="btn_ppk_out"):
            folder_path = open_folder_dialog()
            if folder_path:
                st.session_state["ppk_out"] = folder_path
                st.rerun()
        out_input = st.text_input("Output Directory for .pos File (optional)", key="ppk_out")

    # --- Advanced Settings Expander ---
    with st.expander("⚙️ Advanced RTKLIB Settings"):
        col_opt1, col_opt2, col_opt3 = st.columns(3)
        
        with col_opt1:
            mode_options = {"Kinematic": 2, "DGPS": 1, "Single": 0}
            mode_label = st.selectbox("Positioning Mode", list(mode_options.keys()), index=0)
            mode = mode_options[mode_label]
            
            soltype_options = {"Forward": 0, "Backward": 1, "Combined": 2}
            soltype_label = st.selectbox("Solution Type", list(soltype_options.keys()), index=2)
            soltype = soltype_options[soltype_label]
            
        
        with col_opt2:
            elmask = st.number_input("Elevation Mask (Degrees)", value=15.0, min_value=0.0, max_value=45.0)
            nf = st.selectbox("Frequencies (NF)", [1, 2], index=1)


        with col_opt3:
            '''X 13.27696987
            Y 46.98610233
            Z 2390.023
            '''
            base_lat = st.number_input("Base Station Latitude (decimal degrees)", value=46.98610233, format="%.8f")
            base_lon = st.number_input("Base Station Longitude (decimal degrees)", value=13.27696987, format="%.8f")
            base_height = st.number_input("Base Station Height (meters)", value=2390.023, format="%.3f")
            staff_height_offset = st.number_input("Base Station Staff Height Offset (meters)", value=2.0, format="%.3f")

            base_coords = (base_lat, base_lon, base_height)

    st.markdown("---")

    # --- Execution Button ---
    if st.button("Start PPK Post-Processing", type="primary"):
        if obs_input and nav_input and base_input:
            with st.spinner("Calculating precise camera coordinates via RTKLIB PPK..."):
                try:
                    pos_result = run_ppk_processing(
                        rnx2rtkp_path= rnx2rtkp_path,
                        obs_file=obs_input,
                        nav_file=nav_input,
                        base_file=base_input,
                        out_dir=out_input if out_input else None,
                        mode=mode,
                        soltype=soltype,
                        nf=nf,
                        elmask=elmask,
                        base_coords=base_coords,
                        staff_height_offset=staff_height_offset
                    )
                    st.success(f"PPK successfully completed! Result file:\n`{pos_result}`")
                except Exception as ex:
                    st.error(f"Error during processing: {ex}")
        else:
            st.warning("Please provide paths for Rover OBS, Navigation, and Base OBS files.")


    defaul_pos_file = find_file(rtk_dir,'.pos')[0]

    if "pos_file" not in st.session_state:
        st.session_state["pos_file"] = str(defaul_pos_file)
    if "mrk_file" not in st.session_state:
        st.session_state["mrk_file"] = ""


    with st.expander("⚙️ Change POS and MRK files"):
        col_opt1, col_opt2 = st.columns(2)
        
        with col_opt1:
            if st.button("📁 Browse POS File", key="btn_pos"):
                file_path = open_file_dialog()
                if file_path:
                    st.session_state["pos_file"] = file_path
                    st.rerun()
            pos_input = st.text_input("POS File", key="pos_file")


            interp_options = {"Linear": 'linear', "cubic": 'cubic', "Nearest": 'nearest'}
            interp_label = st.selectbox("Interpolation Mode", list(interp_options.keys()), index=0)
            interp_mode = interp_options[interp_label]

        with col_opt2:

            if st.button("📁 Browse MRK File", key="btn_mrk"):
                file_path = open_file_dialog()
                if file_path:
                    st.session_state["mrk_file"] = file_path
                    st.rerun()
            mrk_input = st.text_input("MRK File", key="mrk_file")
   
    # --- Execution Button ---
    if st.button("Start MRK interpolation", type="primary"):
        if pos_input and mrk_input:
            with st.spinner("Interpolating MRK file..."):
                try:
                    res =interpolate_ppk_to_mrk(pos_file_path=pos_input,mrk_file_path=mrk_input, interp_mode=interp_mode)
                    ppk_path = res[0]
                    st.success(f"Interpolation successfully completed! Saved to: {res[0]} \n Mean Correction: {res[1]:.6f}, Std Dev: {res[2]:.6f}")
                except Exception as ex:
                    st.error(f"Error during processing: {ex}")
        else:
            st.warning("Please provide paths for POS and MRK files.")


    if "rgb_dir" not in st.session_state:
        st.session_state["rgb_dir"] = str(rgb_dir)
    if "ms_dir" not in st.session_state:
        st.session_state["ms_dir"] = str(ms_dir)
    if "ppk_res" not in st.session_state:
        st.session_state["ppk_res"] = str(ppk_path)

    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("📁 Browse RGB folder", key="btn_rgb"):
            file_path = open_folder_dialog()
            if file_path:
                st.session_state["rgb_dir"] = file_path
                st.rerun()
        rgb_input = st.text_input("RGB directory", key="rgb_dir")

    with col2:
        if st.button("📁 Browse MS folder", key="btn_ms"):
            file_path = open_folder_dialog()
            if file_path:
                st.session_state["ms_dir"] = file_path
                st.rerun()
        ms_input = st.text_input("RGB directory", key="ms_dir")

    with col3:
        if st.button("📁 Browse PPK result file", key="btn_ppk"):
            file_path = open_file_dialog()
            if file_path:
                st.session_state["ppk_file"] = file_path
                st.rerun()
        ppk_file_input = st.text_input("PPK result file", key="ppk_file")

        # --- Execution Button ---
    if st.button("Geotag Images", type="primary"):
        if rgb_input and ppk_file_input:
            with st.spinner("Geotagging images with PPK results..."):
                try:
                    update_geotags(rgb_input,ppk_file_input,ms_input)
                    st.success("Sucessfully geotagged images")
                except Exception as ex:
                    st.error(f"Error during processing: {ex}")
        else:
            st.warning("Please provide paths for RGB images and PPK result file.")


def render_radiometry_tab():
    st.header("3. Calibrate radiometry")
    st.write()

    cfg = load_config()
    missions = cfg.get("paths", {}).get("missions", {})
    rtk_dir = ""
    rgb_dir = ""
    ms_dir = ""
    ppk_path = ""

    if not missions:
        st.warning(
            "No missions found, execute file sorter first!"
        )
    else:
        col_set_mission = st.columns(2)
        with col_set_mission[0]:
            # 1. Mission auswählen
            mission_names = list(missions.keys())
            selected_mission = st.selectbox(
                label="Selet a Mission:",
                options=mission_names,
                key="mission_selectbox_rad",
            )

            if selected_mission:
                # 2. Flüge der gewählten Mission auslesen
                mission_data = missions[selected_mission]
                flights_dict = mission_data.get("flights", {})

                if not flights_dict:
                    st.error(f"No flights for mission '{selected_mission}' found.")
                else:
                    flight_names = list(flights_dict.keys())

                    # Flug-Auswahl (selectbox)
                    selected_flight = st.selectbox(
                        label="Select a flight",
                        options=flight_names,
                        key="flight_selectbox_rad",
                    )

                    if selected_flight:
                        # Die spezifischen Pfade für diesen konkreten Flug holen
                        flight_paths = flights_dict[selected_flight]

                        rgb_dir = flight_paths.get("rgb_dir", "")
                        ms_dir = flight_paths.get("ms_dir", "")
                        panel_dirs = flight_paths.get("panels","")

        with col_set_mission[1]:
            copy = st.checkbox("Save results as copy", value=True)
            sun_sensor = st.checkbox("Use sun sensor", value=True)

    if st.button("Calibrate Radiometry", type="primary"):
        if rgb_dir and panel_dirs:
            with st.spinner("Radiometrically correcting images..."):
                try:
                    apply_radiometric_correction(rgb_dir,panel_dirs,ms_dir,sun_sensor=sun_sensor,copy=copy)
                    st.success("Sucessfully calibrated images")
                except Exception as ex:
                    st.error(f"Error during processing: {ex}")
        else:
            st.warning("Please provide paths for RGB images and PPK result file.")



def render_sfm_tab():
    st.header("4. Structure from Motion (SfM) & Orthomosaic")
    st.write("Put together images to 3D models and orthomosaics with OpenDroneMap (ODM).")

def render_results_tab():
    st.header("5. Results")
    st.write("Display of NDVI, Orthomosaics and GCP-RMSE.")