import sys
from pathlib import Path
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.radiometry.main import apply_radiometric_correction
from config.handler import load_config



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

