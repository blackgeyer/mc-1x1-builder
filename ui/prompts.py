"""Input helpers. Every question accepts '?' (help window) and '<' (go back)."""
import getpass

from core import validation
from core.errors import AppError


class Cancelled(Exception):
    """Raised when the user types '<' to leave the current screen."""


class Prompter:
    def __init__(self, app):
        self.app = app

    def _tr(self, key: str, **params) -> str:
        return self.app.tr(key, **params)

    def _read(self, label: str, help_key: str | None) -> str:
        hints = [self._tr("ui.help_hint")] if help_key else []
        hints.append(self._tr("ui.back_hint"))
        prompt = f"{label.rstrip(': ')} {' '.join(hints)}: "
        while True:
            raw = input(prompt).strip()
            if raw == "?" and help_key:
                self.app.con.window(self._tr("help.window_title"), self._tr(help_key))
                self.app.con.wait()
                continue
            if raw == "<":
                raise Cancelled()
            return raw

    def text(self, label: str, help_key: str | None = None, default: str = "",
             validator=None, allow_empty: bool = False) -> str:
        shown = f" [{default}]" if default else ""
        while True:
            raw = self._read(f"{label}{shown}", help_key)
            value = raw or default
            if not value:
                if allow_empty:
                    return ""
                self.app.con.line(self._tr("error.required"))
                continue
            if validator:
                error = validator(value)
                if error:
                    self.app.con.line(self._tr(error))
                    continue
            return value

    def choice(self, title: str, options: list[tuple[str, str]], help_key: str | None = None,
               default: str | None = None) -> str:
        while True:
            if title:
                self.app.con.line(title)
            for number, (_, label) in enumerate(options, 1):
                self.app.con.line(f"  {number}. {label}")
            raw = self._read(self._tr("ui.decide"), help_key)
            if raw == "" and default is not None:
                return default
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1][0]
            self.app.con.line(self._tr("error.bad_choice"))

    def yes_no(self, label: str, help_key: str | None = None, default: bool = True) -> bool:
        yes = {"y", "yes", self._tr("ui.yes").lower()}
        no = {"n", "no", self._tr("ui.no").lower()}
        shown = "Y/n" if default else "y/N"
        while True:
            raw = self._read(f"{label} ({shown})", help_key).lower()
            if raw == "":
                return default
            if raw in yes:
                return True
            if raw in no:
                return False
            self.app.con.line(self._tr("error.bad_choice"))

    def integer(self, label: str, help_key: str | None, low: int, high: int,
                default: int | None = None) -> int:
        def check(value: str) -> str | None:
            number = value[1:] if value.startswith("-") else value
            if not number.isdigit() or not (low <= int(value) <= high):
                return "error.int_range"
            return None

        raw = self.text(label, help_key, default="" if default is None else str(default),
                        validator=check)
        return int(raw)

    def paths(self, hint: str, current: list[str]) -> list[str]:
        """Ask relative paths one per line. Empty line finishes."""
        self.app.con.line(hint)
        if current:
            self.app.con.line(self._tr("prompt.current_items", items=", ".join(current)))
        items: list[str] = []
        while True:
            value = self.text(self._tr("prompt.path_item"), "help.exceptions", allow_empty=True,
                              validator=validation.relative_path_error)
            if not value:
                return items
            items.append(value.replace("\\", "/"))

    def block(self, hint: str) -> str:
        """Multi-line text. A line containing only a dot finishes the input."""
        self.app.con.line(hint)
        lines: list[str] = []
        while True:
            line = input()
            if line.strip() == ".":
                return "\n".join(lines)
            lines.append(line)

    def password(self, label: str) -> str | None:
        first = getpass.getpass(f"{label}: ")
        if not first:
            return None
        second = getpass.getpass(f"{self._tr('prompt.password_repeat')}: ")
        if first != second:
            raise AppError("error.password_mismatch")
        return first

    def message_box(self, title: str, body: str, options: list[tuple[str, str]]) -> str:
        self.app.con.window(title, body)
        return self.choice("", options)
