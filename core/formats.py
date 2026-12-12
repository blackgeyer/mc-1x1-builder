"""pack_format table (data/pack_formats.json). Values come from client.jar when present, else from fallback ranges."""
from typing import Any

from .jsonstore import load_json, save_json
from .paths import PACK_FORMATS_FILE


def _key(version: str) -> tuple[int, ...] | None:
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError:
        return None


def load_table() -> dict[str, dict]:
    data, _ = load_json(PACK_FORMATS_FILE, {})
    entries = data.get("entries", {}) if isinstance(data, dict) else {}
    return entries if isinstance(entries, dict) else {}


def record(version: str, pack_format: Any, source: str) -> None:
    entries = load_table()
    entries[version] = {"pack_format": pack_format, "source": source}
    ordered = dict(sorted(entries.items(), key=lambda kv: _key(kv[0]) or ()))
    save_json(PACK_FORMATS_FILE, {"entries": ordered})


def fallback(version: str, ranges: list) -> Any:
    key = _key(version)
    if key is None:
        return None
    found = None
    for start, value in sorted(ranges, key=lambda r: _key(str(r[0])) or ()):
        start_key = _key(str(start))
        if start_key is not None and start_key <= key:
            found = value
    return found


def suggest(version: str, settings: dict) -> tuple[Any, str]:
    entry = load_table().get(version)
    if entry and entry.get("pack_format") is not None:
        return entry["pack_format"], entry.get("source", "table")
    value = fallback(version, settings.get("pack_format_fallback", []))
    return (value, "fallback") if value is not None else (None, "unknown")


def table_lines() -> list[str]:
    return [f"{v:<10} pack_format {e.get('pack_format')}  ({e.get('source', '?')})"
            for v, e in sorted(load_table().items(), key=lambda kv: _key(kv[0]) or ())]
