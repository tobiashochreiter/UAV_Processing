# -*- coding: utf-8 -*-
"""
Hauptansichten / Tabs der Streamlit App
"""
import sys
import subprocess
from pathlib import Path
import streamlit as st
import rasterio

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
from config.handler import load_config, get_config_odm, update_config_odm, ODM_PRESETS
from config.sensors import get_modes, get_channels
from utils.file_handler import find_file, first_file
import core.sfm.odm_service as odm_service
from core.sfm import main as sfm
from core.results.main import get_index, visualize_index, index_preview,plot_index, STYLE
from utils.raster import preview_rgb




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
    st.header("2. PPK & Geotagging")
    st.write("Perform precise GNSS post-processing (PPK) for your UAV flight data using RTKLIB.")

    cfg = load_config()
    missions = cfg.get("paths", {}).get("missions", {})
    rtk_dir = ""
    rgb_dir = ""
    ms_dir = ""
    ppk_path = ""
    selected_mission = selected_flight = None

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
    
    # Reset defaults whenever another flight is selected (no stale paths, no IndexError)
    sig = (selected_mission, selected_flight)
    if st.session_state.get("ppk_sig") != sig:
        st.session_state.update({
            "ppk_sig": sig,
            "ppk_obs": first_file(rtk_dir, ".obs"),
            "ppk_out": str(rtk_dir),
            "pos_file": first_file(rtk_dir, ".pos"),
            "mrk_file": first_file(rtk_dir, ".mrk"),
            "rgb_dir": str(rgb_dir),
            "ms_dir": str(ms_dir),
        })
    st.session_state.setdefault("ppk_nav", "")
    st.session_state.setdefault("ppk_base", "")
    st.session_state.setdefault("ppk_file", "")
    st.session_state.setdefault("mrk_file", "")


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
                    st.session_state["pos_file"] = str(pos_result)
                    st.success(f"PPK successfully completed! Result file:\n`{pos_result}`")
                except Exception as ex:
                    st.error(f"Error during processing: {ex}")
        else:
            st.warning("Please provide paths for Rover OBS, Navigation, and Base OBS files.")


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
                    ppk_path = str(res[0])
                    st.session_state["ppk_file"] = ppk_path
                    st.success(f"Interpolation successfully completed! Saved to: {res[0]} \n Mean Correction: {res[1]:.6f}, Std Dev: {res[2]:.6f}")
                except Exception as ex:
                    st.error(f"Error during processing: {ex}")
        else:
            st.warning("Please provide paths for POS and MRK files.")

    
    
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
        ms_input = st.text_input("MS directory", key="ms_dir")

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
    panel_dirs = []
    ppk_path = ""
    calibrate_rgb = False
    copy = True
    sun_sensor = True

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
                        panel_dirs = flight_paths.get("panels",[])

        with col_set_mission[1]:
            #copy = st.checkbox("Save results as copy", value=True)
            sun_sensor = st.checkbox("Use sun sensor", value=True)
            calibrate_rgb = st.checkbox("Also calibrate RGB (JPG, not physical reflectance)", value=False)

    if st.button("Calibrate Radiometry", type="primary"):
        if (ms_dir or rgb_dir) and panel_dirs:
            with st.spinner("Radiometrically correcting images..."):
                try:
                    apply_radiometric_correction(rgb_dir,panel_dirs,ms_dir,
                                                 sun_sensor=sun_sensor,copy=copy,calibrate_rgb=calibrate_rgb)
                    st.success("Sucessfully calibrated images")
                except Exception as ex:
                    st.error(f"Error during processing: {ex}")
        else:
            st.warning("Please select a flight with panel folders.")



def render_sfm_tab():
    st.header("4. Structure from Motion (SfM) & Orthomosaic")
    st.write("Put together images to 3D models and orthomosaics with OpenDroneMap (ODM).")

    cfg = get_config_odm()

    # ---------- 1. Node connection and status ----------
    with st.expander("⚙️ Node settings"):
        c1, c2, c3 = st.columns(3)
        node_mode = c1.selectbox("Node mode", ["local", "remote"],
                                 index=["local", "remote"].index(cfg["mode"]))
        host = c2.text_input("Host", value=cfg["host"])
        port = c3.number_input("Port", value=int(cfg["port"]), step=1)
        if st.button("Save node settings"):
            update_config_odm({"mode": node_mode, "host": host, "port": int(port)})
            st.rerun()

    status = odm_service.get_status(cfg["mode"], cfg["host"], int(cfg["port"]))
    messages = {
        "READY": ("success", "NodeODM is ready."),
        "NO_DOCKER": ("error", "Docker not found. Install Docker Desktop first."),
        "DOCKER_OFF": ("warning", "Docker is installed but not running. Please start Docker Desktop."),
        "NODE_OFF": ("info", "NodeODM is not running."),
        "REMOTE_OFF": ("error", f"Remote node {cfg['host']}:{cfg['port']} not reachable."),
    }
    level, text = messages[status]
    getattr(st, level)(text)

    if cfg["mode"] == "local":
        b1, b2 = st.columns(2)
        if status == "NODE_OFF" and b1.button("Start NodeODM"):
            with st.spinner("Starting container (first start downloads the image, ~1 GB)..."):
                try:
                    odm_service.start_from_config()
                    st.rerun()
                except Exception as ex:
                    st.error(f"Could not start NodeODM: {ex}")
        if status == "READY" and b2.button("Stop NodeODM"):
            try:
                odm_service.stop_from_config()
                st.rerun()
            except Exception as ex:
                st.error(f"Could not stop NodeODM: {ex}")

    st.markdown("---")

    # ---------- 2. Select data source ----------
    full_cfg = load_config()
    missions = full_cfg.get("paths", {}).get("missions", {})
    out_dir = full_cfg.get("paths", {}).get("out_dir", "")
    if not out_dir:
        st.warning("No out_dir in config, execute file sorter first!")
        return
    run_dir = str(Path(out_dir) / "odm_runs")

    source = st.radio("Data source", ["Mission / flight", "Custom folders"],
                      horizontal=True, key="sfm_source")

    if source == "Mission / flight":
        if not missions:
            st.warning("No missions found, execute file sorter first!")
            return
        c1, c2 = st.columns(2)
        mission = c1.selectbox("Mission", list(missions.keys()), key="mission_sfm")
        flights = missions[mission].get("flights", {})
        flight = c2.selectbox("Flight", list(flights.keys()), key="flight_sfm")
        if not flight:
            st.error(f"No flights for mission '{mission}' found.")
            return
        rgb_dir = flights[flight].get("rgb_dir", "")
        ms_dir = flights[flight].get("ms_dir", "")
        run_label = mission
    else:
        for key in ("sfm_rgb_dir", "sfm_ms_dir"):
            st.session_state.setdefault(key, "")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("📁 Browse RGB folder", key="btn_sfm_rgb"):
                p = open_folder_dialog()
                if p:
                    st.session_state["sfm_rgb_dir"] = p
                    st.rerun()
            rgb_dir = st.text_input("RGB folder (optional)", key="sfm_rgb_dir")
        with c2:
            if st.button("📁 Browse MS folder", key="btn_sfm_ms"):
                p = open_folder_dialog()
                if p:
                    st.session_state["sfm_ms_dir"] = p
                    st.rerun()
            ms_dir = st.text_input("MS folder (optional)", key="sfm_ms_dir")
        run_label = Path(rgb_dir or ms_dir).name or "custom"

    # ---------- 3. Processing options ----------
    modes = get_modes()
    channel_names = get_channels()

    c1, c2, c3 = st.columns(3)
    mode = c1.selectbox("Channels", list(modes.keys()) + ["custom"], key="sfm_mode")
    calibration = c2.selectbox("Calibration", list(sfm.CALIBRATION_MODES.keys()), key="sfm_calib")
    preset = c3.selectbox("Preset", list(ODM_PRESETS.keys()), key="sfm_preset")

    custom_channels = None
    if mode == "custom":
        custom_channels = set(st.multiselect(
            "Select channels", list(channel_names.keys()),
            format_func=lambda c: f"{c} ({channel_names[c]})", key="sfm_custom"))

    if mode == "rgb" and calibration == "odm":
        st.warning("ODM's internal calibration is designed for multispectral data, not RGB JPGs.")

    # ---------- 4. Image count and RAM check ----------
    images = []
    try:
        dirs, _ = sfm.resolve_calibration(calibration, [rgb_dir, ms_dir])
        channels = sfm.resolve_channels(mode, custom_channels)
        images = sfm.collect_images(dirs, channels)
    except Exception as ex:
        st.error(str(ex))

    needed = odm_service.estimate_needed_ram_gb(len(images))
    available = odm_service.docker_available_ram_gb() if cfg["mode"] == "local" else None
    st.caption(f"{len(images)} images selected, estimated RAM need ~{needed:.1f} GB"
               + (f", Docker has {available:.1f} GB" if available else ""))
    if available and needed > available * 0.85:
        st.warning("Rough estimate: RAM might be tight for this set (the estimate is conservative). "
                   "If the task fails with exit code 137, lower the quality or give Docker more memory.")
        st.code(odm_service.wslconfig_hint(), language="ini")

    # ---------- 5. Start task ----------
    if st.button("Start ODM task", type="primary", disabled=(status != "READY" or not images)):
        with st.spinner(f"Uploading {len(images)} images..."):
            try:
                new_uuid = sfm.start_task(
                    mode=mode, dirs=[rgb_dir, ms_dir], run_dir=run_dir,
                    calibration=calibration, preset=preset,
                    custom_channels=custom_channels,
                    name=f"{run_label}_{mode}_{calibration}",
                )
                st.session_state["odm_uuid"] = new_uuid
                st.session_state["sfm_run"] = new_uuid   # select the new run once
            except Exception as ex:
                st.error(f"Could not start task: {ex}")

    st.markdown("---")

    # ---------- 6. Monitor a task (new or earlier run) ----------
    runs = sfm.list_runs(run_dir) if Path(run_dir).is_dir() else []
    run_ids = [r["uuid"] for r in runs]
    new_uuid = st.session_state.get("odm_uuid")
    if new_uuid and new_uuid not in run_ids:
        run_ids.insert(0, new_uuid)

    if run_ids:
        labels = {r["uuid"]: f"{r['name']} ({r['uuid'][:8]})" for r in runs}
        # Drop a stale selection that is no longer in the list
        if st.session_state.get("sfm_run") not in run_ids:
            st.session_state["sfm_run"] = run_ids[0]
        uuid = st.selectbox("Run", run_ids, key="sfm_run",
                            format_func=lambda u: labels.get(u, u))
        _task_monitor(uuid, run_dir)
    else:
        st.info("No ODM runs yet.")


@st.fragment(run_every=5)
def _task_monitor(uuid: str, run_dir: str):
    """Poll the node every 5 s; only this fragment reruns, not the whole page."""
    try:
        s = sfm.get_task_status(uuid)
    except LookupError as ex:
        st.warning(str(ex))
        return
    except ConnectionError as ex:
        st.error(str(ex))
        return

    st.progress(min(s["progress"], 100.0) / 100, text=f"{s['status']} ({s['progress']:.0f} %)")
    if s["processing_s"] is not None:
        st.caption(f"Processing time on node: {s['processing_s'] / 60:.1f} min")

    if s["status"] in ("RUNNING", "QUEUED"):
        if st.button("Cancel task", key=f"cancel_{uuid}"):
            sfm.cancel_task(uuid)

    if s["status"] == "FAILED":
        st.error(s["last_error"] or "Task failed.")
        with st.expander("ODM log (last lines)"):
            st.code("\n".join(sfm.get_task_log(uuid)), language="text")

    if s["status"] == "COMPLETED":
        if st.button("Download results", key=f"dl_{uuid}"):
            bar = st.progress(0.0, text="Downloading...")
            try:
                found = sfm.download_results(
                    uuid, run_dir,
                    progress_callback=lambda p: bar.progress(min(p, 100) / 100, text="Downloading..."))
                sfm.finalize_run(run_dir, uuid)
                st.success("Results downloaded.")
                st.json(found)
            except Exception as ex:
                st.error(f"Download failed: {ex}")



@st.cache_data(show_spinner=False)
def _cached_rgb_preview(path: str, mtime: float, max_size: int):
    return preview_rgb(path, max_size=max_size)


@st.cache_data(show_spinner=False)
def _cached_index_preview(ortho: str, name: str, mtime: float, max_size: int):
    return index_preview(ortho, name, max_size)

def render_results_tab():
    st.header("5. Results")
    st.write("Display of Results and calulate indices.")

    out_dir = load_config().get("paths", {}).get("out_dir", "")
    run_dir = Path(out_dir) / "odm_runs"
    runs = [r for r in sfm.list_runs(str(run_dir)) if r.get("results")] if run_dir.is_dir() else []
    if not runs:
        st.info("No downloaded ODM results yet.")
        return

    labels = {r["uuid"]: f"{r['name']} ({r['uuid'][:8]})" for r in runs}
    uuid = st.selectbox("Run", list(labels), format_func=labels.get, key="res_run")
    run = next(r for r in runs if r["uuid"] == uuid)
    ortho = run["results"].get("orthophoto")
    if not ortho:
        st.warning("This run has no orthophoto.")
        return
    results_dir = run["results_dir"]
    mtime = Path(ortho).stat().st_mtime
    
    st.caption(f"{run['mode']} | {run['calibration']} | {run['n_images']} images")
    max_size = st.select_slider("Preview size (px)", [750, 1500, 3000], value=1500)
    if ortho:
        st.image(_cached_rgb_preview(ortho, mtime, max_size), caption="Orthophoto (false colour if multispectral)")

    # indices are only offered if the needed bands exist in this ortho

    with rasterio.open(ortho) as src:
        bands = set(src.descriptions)
    from core.results.indices import INDICES
    available = [n for n, (_, need) in INDICES.items() if need <= bands]
    if not available:
        st.info("No spectral index possible with this run (needs multispectral bands).")
        return
    if run.get("calibration") != "panel":
        st.warning("Run is not panel-calibrated: values are not reflectance, indices are only indicative.")

    name = st.selectbox("Index", available, key="res_index")
    data, extent = _cached_index_preview(ortho, name, mtime, max_size)
    st.pyplot(plot_index(data, extent, name))
    if st.button("Compute full-resolution index (GeoTIFF)"):
        with st.spinner(f"Computing {name} in full resolution..."):
            tif = get_index(ortho, results_dir, name)
        st.success(f"Saved: {tif}")



def render_validation_tab():
    st.header("6. Validation")
    st.write("Calculate accuracies and validate results")