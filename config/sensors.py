"""Sensor definitions (channels and processing modes) read from settings.yaml."""
from config.handler import load_config

# Fallback if the YAML has no sensor definitions yet (first start)
DEFAULT_CHANNELS = {"D": "RGB", "G": "Green", "R": "Red", "RE": "RedEdge", "NIR": "NIR"}
DEFAULT_MODES = {
    "rgb": ["D"],
    "rgb_nir": ["D", "NIR"],
    "ms_all": ["G", "R", "NIR", "RE"],
    "all": ["D", "G", "R", "NIR", "RE"]
}


def get_channels() -> dict[str, str]:
    """Return {file suffix: band name}."""
    return load_config().get("sensors", {}).get("channels", DEFAULT_CHANNELS)


def get_modes() -> dict[str, list[str]]:
    """Return {mode name: [file suffixes]}."""
    return load_config().get("sensors", {}).get("modes", DEFAULT_MODES)


def resolve_channels(mode: str, custom_channels: set[str] | None = None) -> set[str]:
    """Return the set of channel suffixes for a mode.

    For mode "custom" the user-selected channels are validated against
    the channels defined for the sensor.
    """
    channels = get_channels()
    if mode == "custom":
        selected = set(custom_channels or [])
        if not selected:
            raise ValueError("No channels selected.")
        unknown = selected - set(channels)
        if unknown:
            raise ValueError(f"Unknown channels: {sorted(unknown)}")
        return selected

    modes = get_modes()
    if mode not in modes:
        raise ValueError(f"Unknown mode '{mode}'. Use one of {list(modes)} or 'custom'.")
    return set(modes[mode])