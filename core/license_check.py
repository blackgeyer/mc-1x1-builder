"""Detects the license named in a material's LICENSE.txt and checks it against the project license."""
import re

_PATTERNS = [
    (r"\bCC0\b", "CC0-1.0"),
    (r"CC[ -]BY[ -]NC[ -]SA", "CC-BY-NC-SA-4.0"),
    (r"CC[ -]BY[ -]NC[ -]ND", "CC-BY-NC-ND-4.0"),
    (r"CC[ -]BY[ -]NC", "CC-BY-NC-4.0"),
    (r"CC[ -]BY[ -]SA", "CC-BY-SA-4.0"),
    (r"CC[ -]BY[ -]ND", "CC-BY-ND-4.0"),
    (r"CC[ -]BY", "CC-BY-4.0"),
    (r"MIT License", "MIT"),
    (r"All Rights Reserved", "ARR"),
]


def detect(text: str) -> str | None:
    for pattern, name in _PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return name
    return None


def check(material: str | None, project: str) -> str | None:
    """None if compatible, otherwise a reason key (license.reason.<key>)."""
    if material is None:
        return "unknown"
    if material == "ARR":
        return "arr"
    if "ND" in material:
        return "nd"
    if "NC" in material and "NC" not in project:
        return "nc"
    if "SA" in material and "SA" not in project:
        return "sa"
    return None
