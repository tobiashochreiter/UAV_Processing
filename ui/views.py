"""
Hauptansichten / Tabs der Streamlit App
"""
import streamlit as st

def render_precheck_tab():
    st.header("1. Metadaten & Precheck")
    st.write("Prüfen Sie hier die Rohdaten und RTK-Tags Ihrer Befliegung.")

def render_processing_tab():
    st.header("2. Pipeline-Prozessierung")
    st.write("Starten Sie PPK, Radiometrie und SfM.")
