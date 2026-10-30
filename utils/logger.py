"""
Zentrales Logging-System für Konsole und GUI-Anzeige
"""
import logging

def setup_logger():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    return logging.getLogger("UAV_Pipeline")
