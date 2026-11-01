@echo off
title UAV Processing Master
:: Wechselt automatisch in den Ordner, in dem diese Batch-Datei liegt
cd /d "%~dp0"

echo Starte Streamlit Dashboard...
streamlit run app.py

pause