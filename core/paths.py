"""All filesystem locations. Relative paths in settings are resolved from the program folder."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
DEFAULTS_FILE = CONFIG_DIR / "defaults.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
DATA_DIR = BASE_DIR / "data"
PACK_FORMATS_FILE = DATA_DIR / "pack_formats.json"
LOCALES_DIR = BASE_DIR / "locales"


def resolve(value: str) -> Path:
    return (BASE_DIR / value).resolve()
