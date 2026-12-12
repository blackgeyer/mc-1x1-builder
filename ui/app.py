"""Application object shared by all screens: settings, texts, console, log, HTTP session, error guard."""
import requests

from core import logs
from core.errors import AppError
from core.fsutil import make_dir
from core.i18n import Localizer
from core.jsonstore import load_json, save_json
from core.paths import SETTINGS_FILE, resolve
from core.settings import load_settings

from .console import Console
from .prompts import Cancelled, Prompter


def _set_path(data: dict, path: tuple, value) -> None:
    for key in path[:-1]:
        data = data.setdefault(key, {})
    data[path[-1]] = value


class App:
    def __init__(self):
        self.settings, self.notes = load_settings()
        overrides, _ = load_json(SETTINGS_FILE, {})
        self.overrides: dict = overrides if isinstance(overrides, dict) else {}
        self._texts = Localizer(self.settings["locale_dir"], self.settings["locale"])
        self.notes += self._texts.notes
        self.con = Console()
        self.prompt = Prompter(self)
        self.log, log_info = logs.setup(resolve(self.settings["reports_dir"]))
        if log_info.startswith("unavailable"):
            self.notes.append(f"report log {log_info}")
        self.session = requests.Session()
        self.session.headers["User-Agent"] = self.settings["network"]["user_agent"]
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        for key in ("projects_dir", "archives_dir", "catalogs_dir", "cache_dir"):
            try:
                make_dir(resolve(self.settings[key]))
            except AppError as exc:
                self.notes.append(self.tr(exc.key, **exc.params))

    def tr(self, key: str, **params) -> str:
        return self._texts.t(key, **params)

    def set_setting(self, path: tuple, value) -> None:
        """Change one setting and write only the user overrides to config/settings.json."""
        _set_path(self.overrides, path, value)
        _set_path(self.settings, path, value)
        try:
            save_json(SETTINGS_FILE, self.overrides)
        except OSError as exc:
            raise AppError("error.io", path=str(SETTINGS_FILE), reason=str(exc)) from exc

    def guard(self, func, *args):
        """Run a screen. Known errors and '<' are shown in a window; the program keeps running."""
        try:
            return func(*args)
        except Cancelled:
            self.con.line(self.tr("ui.cancelled"))
            self.con.wait()
        except AppError as exc:
            self.log.error(f"{exc.key} {exc.params}")
            self.con.window(self.tr("notice.title"), self.tr(exc.key, **exc.params))
            self.con.wait()
        except Exception as exc:
            self.log.exception("unexpected error")
            self.con.window(self.tr("notice.title"), self.tr("error.unexpected", reason=str(exc)))
            self.con.wait()
        return None
