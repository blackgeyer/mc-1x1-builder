"""Input checks. Each function returns a locale key on error, or None when the value is fine."""
import re

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,47}$")
VERSION_RE = re.compile(r"^\d+(\.\d+)*$")
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


def name_error(name: str) -> str | None:
    if not NAME_RE.match(name):
        return "error.name_chars"
    if name.upper() in RESERVED_NAMES:
        return "error.name_reserved"
    return None


def relative_path_error(value: str) -> str | None:
    path = value.replace("\\", "/").strip()
    if not path or path.startswith("/") or ":" in path or ".." in path.split("/"):
        return "error.relative_path"
    return None
