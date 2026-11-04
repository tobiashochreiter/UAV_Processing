@echo off
title UAV Processing Master
:: Wechselt automatisch in den Ordner, in dem diese Batch-Datei liegt
cd /d "%~dp0"

:: 1. Create virtual environment if not existing
if not exist ".venv" (
    echo [.venv is created...]
    python -m venv .venv
)

:: 2. Activate virtual environment
call .venv\Scripts\activate

:: 3. update pip and istall uv
echo [Setup] Installing uv...
python -m pip install --upgrade pip >nul
python -m pip install uv >nul

:: 4. Abhaengigkeiten blitzschnell mit uv installieren
echo [Setup] Installing dependencies with uv...
uv pip install -r requirements.txt

:: 5. Start app
echo Starting Streamlit Dashboard...
.venv\Scripts\streamlit run app.py

pause