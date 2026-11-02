"""
Wiederverwendbare Streamlit UI-Elemente
"""
import streamlit as st
import sys
import subprocess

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
    
def open_file_dialog():
    """Öffnet das native Windows-Fenster zur Dateiauswahl sicher über einen Subprozess."""
    cmd = [
        sys.executable, "-c",
        "import tkinter as tk; from tkinter import filedialog; root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); print(filedialog.askopenfilename())"
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        path = result.stdout.strip()
        return path if path else None
    except Exception as e:
        st.error(f"Fehler beim Öffnen des Dateidialogs: {e}")
        return None
