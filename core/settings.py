"""Settings = config/defaults.json overlaid by config/settings.json (written by the TUI)."""
from copy import deepcopy

from .errors import AppError
from .jsonstore import load_json, save_json
from .paths import DEFAULTS_FILE, SETTINGS_FILE


def _merge(base: dict, override: dict) -> dict:
    out = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_settings() -> tuple[dict, list[str]]:
    notes: list[str] = []
    defaults, _ = load_json(DEFAULTS_FILE, None)
    if not isinstance(defaults, dict):
        raise AppError("error.defaults_missing", path=str(DEFAULTS_FILE))
    user, note = load_json(SETTINGS_FILE, {})
    if note:
        notes.append(note)
    if not isinstance(user, dict):
        notes.append(f"{SETTINGS_FILE.name} has an unexpected structure, defaults used")
        user = {}
    return _merge(defaults, user), notes


def save_settings(settings: dict) -> None:
    save_json(SETTINGS_FILE, settings)
