import yaml
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "settings.yaml"

# Defaults used until the user changes something in the GUI
DEFAULT_ODM = {
    "mode": "local",        # local | remote
    "host": "localhost",
    "port": 3000,
    "timeout": 120,
    "mem_gb": None,         # None = derive from Docker RAM at start
    "cpus": 4,
    "image_tag": "latest",
    "options": {
        "feature-quality": "high",
        "pc-quality": "medium",
        "orthophoto-resolution": 5,
        "dsm": True,
    },
}

# Named option sets; a preset is applied on top of the stored options
ODM_PRESETS = {
    "test": {
        "feature-quality": "lowest",
        "pc-quality": "lowest",
        "orthophoto-resolution": 20,
        "fast-orthophoto": True,
        "dsm": False,
        # Keep pixel values as unchanged as possible (reflectance)
        "texturing-skip-global-seam-leveling": True,
        "texturing-skip-local-seam-leveling": True,
    },
    "production": {
        "feature-quality": "high",
        "pc-quality": "medium",
        "orthophoto-resolution": 5,
        "dsm": True,
        "texturing-skip-global-seam-leveling": True,
        "texturing-skip-local-seam-leveling": True,
    },
}

def load_config() -> dict:
    """Loads the config.yaml file."""
    if not CONFIG_FILE.exists():
        return {}
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        print(f"[Config Error] Could not load config: {e}")
        return {}

def update_config_path(key: str, value: str):
    """Updates a path in the config.yaml file."""
    config = load_config()
    
    if "paths" not in config:
        config["paths"] = {}
    
    config["paths"][key] = value

    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.safe_dump(config, f, default_flow_style=False, sort_keys=False)
        print(f"[Config] Successfully updated '{key}' -> {value}")
    except Exception as e:
        print(f"[Config Error] Could not save config: {e}")


def update_config_sensor(key_or_dict, value=None):
    """
    Actualises either a single sensor key or the whole sensor block
    """
    config = load_config()
    
    if "sensors" not in config:
        config["sensors"] = {}
        
    if isinstance(key_or_dict, dict):
        # If dictionary is passed update whole block
        config["sensors"].update(key_or_dict)
    else:
        # Classical: only one key and value
        config["sensors"][key_or_dict] = value

    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.safe_dump(config, f, default_flow_style=False, sort_keys=False)
        print(f"[Config] Sensor-Konfiguration erfolgreich aktualisiert.")
    except Exception as e:
        print(f"[Config Error] Could not save config: {e}")


def get_config_odm() -> dict:
    """Return the odm block merged over the defaults (missing keys fall back)."""
    stored = load_config().get("odm", {})
    merged = {**DEFAULT_ODM, **stored}
    # Merge options separately so a partial options dict keeps the other defaults
    merged["options"] = {**DEFAULT_ODM["options"], **stored.get("options", {})}
    return merged


def update_config_odm(key_or_dict, value=None):
    """Update either a single odm key or several keys at once."""
    config = load_config()
    config.setdefault("odm", {})

    if isinstance(key_or_dict, dict):
        config["odm"].update(key_or_dict)
    else:
        config["odm"][key_or_dict] = value

    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.safe_dump(config, f, default_flow_style=False, sort_keys=False)
        print("[Config] ODM configuration updated.")
    except Exception as e:
        print(f"[Config Error] Could not save config: {e}")