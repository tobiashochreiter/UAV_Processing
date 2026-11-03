import yaml
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "settings.yaml"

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