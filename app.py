"""
🚀 Einstiegspunkt für das Streamlit Frontend
Aufruf via Terminal: streamlit run app.py
"""
import streamlit as st
from ui.views import render_precheck_tab, render_processing_tab

st.set_page_config(page_title="UAV Processing Pipeline", layout="wide")
st.title("🚁 Automatisierte UAV-Datenprozessierung")

# Tabs für das Frontend
tab1, tab2, tab3 = st.tabs(["📋 Precheck", "⚙️ Prozessierung", "📊 Ergebnisse & Validierung"])

with tab1:
    render_precheck_tab()

with tab2:
    render_processing_tab()

with tab3:
    st.header("3. Ergebnisse")
    st.write("Anzeige von NDVI, Orthomosaiken und GCP-RMSE.")
