"""
Wiederverwendbare Streamlit UI-Elemente
"""
import streamlit as st

def file_path_input(label: str, default_val: str = "") -> str:
    """Benutzerfreundliche Pfadeingabe für lokale Verzeichnisse."""
    return st.text_input(label, value=default_val)
