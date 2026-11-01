"""
Modul 1: Precheck & Metadaten-Scan
- Liest EXIF/XMP-Metadaten der UAV-Bilder aus
- Prüft RTK-Fix-Status und Koordinaten
- Filtert unscharfe oder fehlerhafte Bilder
"""


from core.precheck_sub.file_sorter import analyze_m3m_folder, execute_m3m_copy

def run_full_precheck(
    raw_dir_str: str, 
    out_dir_str: str, 
    panel_window_min: float = 5.0,
    copy_previous_pos: bool = False
) -> dict:
    """
    Führt den kompletten Precheck-Workflow aus.
    Hier können später noch weitere Prüfungen (z.B. MRK-Validator, EXIF-Check) ergänzt werden.
    """
    
    # 1. Schritt: Den File-Sorter / Ordner-Analyser aufrufen
    sorter_result = analyze_m3m_folder(
        raw_dir_str=raw_dir_str,
        out_dir_str=out_dir_str,
        panel_window_min=panel_window_min,
        copy_previous_pos=copy_previous_pos
    )
    
    # Wenn hier schon ein Fehler auftritt (z.B. Ordner nicht da), direkt abbrechen
    if sorter_result["status"] == "ERROR":
        return sorter_result
        
    # (Optionaler Platz für zukünftige Precheck-Module)
    # mrk_result = validate_mrk_files(...)
    
    # 2. Schritt: Alle Ergebnisse in einem zentralen Master-Report bündeln
    master_result = {
        "status": "SUCCESS",
        "file_sorter": sorter_result,  # Enthält den Plan, die Warnungen etc.
        "total_files": sorter_result["total_files"],
        "total_size_bytes": sorter_result["total_size_bytes"],
        "todo_size_bytes": sorter_result["todo_size_bytes"],
        "enough_space": sorter_result["enough_space"],
        "warnings": sorter_result["warnings"],
        "report_lines": sorter_result["report_lines"]
    }
    
    return master_result





