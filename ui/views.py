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

from core.precheck import run_full_precheck  
from core.precheck_sub.file_sorter import execute_m3m_copy

def open_folder_dialog():
    """Öffnet das native Windows-Fenster sicher über einen Subprozess (verhindert Streamlit-Crash)."""
    # Ein winziges, isoliertes Python-Skript wird im Hintergrund gestartet, nur um das Tkinter-Fenster anzuzeigen
    cmd = [
        sys.executable, "-c",
        "import tkinter as tk; from tkinter import filedialog; root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); print(filedialog.askdirectory())"
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        folder_path = result.stdout.strip()
        return folder_path if folder_path else None
    except Exception as e:
        st.error(f"Fehler beim Öffnen des Dialogs: {e}")
        return None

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


def render_processing_tab():
    """Platzhalter für den nächsten Schritt (Prozessierung / PPK)."""
    st.header("2. Pipeline-Prozessierung")
    st.write("Starten Sie PPK, Radiometrie und SfM.")