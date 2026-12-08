"""
Einstiegspunkt für das Streamlit Frontend
Aufruf via Terminal: streamlit run app.py
"""
import streamlit as st
#from ui.views import render_precheck_tab, render_ppk_tab, render_radiometry_tab
import ui.views as views
from pathlib import Path
from config.handler import update_config_path

project_root = Path(__file__).resolve().parents[0]
rtklib_path = project_root / "bin" / "rtklib" / "rnx2rtkp.exe"
exiftool_path = project_root / "bin" / "exiftool" / "exiftool.exe"

update_config_path("project_root", str(project_root))   
update_config_path("rtklib_path", str(rtklib_path))
update_config_path("exiftool_path", str(exiftool_path))

st.set_page_config(page_title="UAV Processing", layout="wide", page_icon="icon.ico")
st.title("Automatic UAV Data Processing")

# Tabs für das Frontend
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["Precheck", "PPK","Radiometric ","SfM", "Results", "Validation"],)

with tab1:
    views.render_precheck_tab()

with tab2:
    views.render_ppk_tab()

with tab3:
    views.render_radiometry_tab()

with tab4:
    views.render_sfm_tab()

with tab5:
    views.render_results_tab()

with tab6:
    views.render_validation_tab()
