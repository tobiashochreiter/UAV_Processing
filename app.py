"""
Einstiegspunkt für das Streamlit Frontend
Aufruf via Terminal: streamlit run app.py
"""
import streamlit as st
from ui.views import render_precheck_tab, render_ppk_tab
from pathlib import Path
from config.handler import update_config_path

project_root = Path(__file__).resolve().parents[0]
rtklib_path = project_root / "bin" / "rtklib" / "rnx2rtkp.exe"
exiftool_path = project_root / "bin" / "exiftool" / "exiftool.exe"

update_config_path("project_root", str(project_root))   
update_config_path("rtklib_path", str(rtklib_path))
update_config_path("exiftool_path", str(exiftool_path))

st.set_page_config(page_title="UAV Processing Pipeline", layout="wide")
st.title("Automatisierte UAV-Datenprozessierung")

# Tabs für das Frontend
tab1, tab2, tab3, tab4 = st.tabs(["Precheck", "PPK","SfM", "Ergebnisse & Validierung"])

with tab1:
    render_precheck_tab()

with tab2:
    render_ppk_tab()


with tab3:
    st.header("3. Structure from Motion (SfM) & Orthomosaik")
    st.write("Zusammenführung von Bildern zu 3D-Modellen und Orthomosaiken mit OpenDroneMap (ODM).")

with tab4:
    st.header("4. Ergebnisse")
    st.write("Anzeige von NDVI, Orthomosaiken und GCP-RMSE.")
