"""UI text comes from <locale_dir>/<locale>.yml. The bundled en_US.yml is the fallback for missing keys."""
import yaml

from .paths import LOCALES_DIR, resolve


def _flatten(data: dict, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in data.items():
        full = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(_flatten(value, full + "."))
        else:
            flat[full] = "" if value is None else str(value)
    return flat


class Localizer:
    def __init__(self, locale_dir: str, locale: str):
        self.notes: list[str] = []
        primary = resolve(locale_dir) / f"{locale}.yml"
        bundled = LOCALES_DIR / "en_US.yml"
        self._strings = self._load(primary)
        if primary.resolve() == bundled.resolve():
            self._fallback: dict[str, str] = {}
        else:
            self._fallback = self._load(bundled)

    def _load(self, path) -> dict[str, str]:
        if not path.is_file():
            self.notes.append(f"locale file not found: {path}")
            return {}
        try:
            with path.open(encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            self.notes.append(f"locale file damaged: {path} ({exc})")
            return {}
        if not isinstance(data, dict):
            self.notes.append(f"locale file damaged: {path}")
            return {}
        return _flatten(data)

    def t(self, key: str, **params) -> str:
        text = self._strings.get(key) or self._fallback.get(key) or key
        if not params:
            return text
        try:
            return text.format(**params)
        except (KeyError, IndexError, ValueError):
            return text
