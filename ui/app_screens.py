"""Top-level screens (main menu, global settings, about) and the non-interactive -s mode."""
from core import formats, license_check, projects
from core.errors import AppError
from core.textures import RESIZE_METHODS
from ui import project_screens as ps
from ui.prompts import Cancelled

SETTING_FIELDS = [
    # (label, help key, settings path, kind, choices)
    ("locale_dir", "help.setting.locale_dir", ("locale_dir",), "text", None),
    ("locale", "help.setting.locale", ("locale",), "text", None),
    ("projects_dir", "help.setting.projects_dir", ("projects_dir",), "text", None),
    ("archives_dir", "help.setting.archives_dir", ("archives_dir",), "text", None),
    ("catalogs_dir", "help.setting.catalogs_dir", ("catalogs_dir",), "text", None),
    ("cache_dir", "help.setting.cache_dir", ("cache_dir",), "text", None),
    ("reports_dir", "help.setting.reports_dir", ("reports_dir",), "text", None),
    ("mojang_manifest_url", "help.setting.mojang_manifest_url",
     ("mojang_manifest_url",), "text", None),
    ("network_timeout_s", "help.setting.network_timeout_s", ("network", "timeout_s"), "int", None),
    ("network_retries", "help.setting.network_retries", ("network", "retries"), "int", None),
    ("defaults_author", "help.setting.defaults_author", ("defaults", "author"), "text", None),
    ("defaults_license", "help.setting.defaults_license", ("defaults", "license"), "choice",
     ps.LICENSE_CODES),
    ("defaults_archive_format", "help.setting.defaults_archive_format",
     ("defaults", "archive_format"), "choice", ["zip", "rar", "tar.gz"]),
    ("defaults_size", "help.setting.defaults_size", ("defaults", "size"), "int", None),
    ("defaults_method", "help.setting.defaults_method", ("defaults", "method"), "choice",
     list(RESIZE_METHODS)),
    ("auto_projects", "help.setting.auto_projects", ("auto_projects",), "list", None),
]


def _current(app, path: tuple):
    value = app.settings
    for key in path:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def _display(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(v) for v in value) or "-"
    return "-" if value is None else str(value)


def _edit(app, label, help_key, path, kind, choices) -> None:
    tr = app.tr
    current = _current(app, path)
    prompt_label = tr("prompt.setting_value", key=label)
    if kind == "text":
        value = app.prompt.text(prompt_label, help_key, default=str(current or ""), allow_empty=True)
    elif kind == "int":
        value = app.prompt.integer(prompt_label, help_key, 0, 1_000_000, default=current)
    elif kind == "choice":
        value = app.prompt.choice(prompt_label, [(c, c) for c in choices], help_key, default=current)
    else:
        value = app.prompt.paths(tr("prompt.items_hint"), current or [])
    app.set_setting(path, value)
    app.con.window(tr("settings.title"), tr("settings.saved"))
    app.con.wait()


def _rebuild(app) -> None:
    def progress(index: int, total: int, version: str) -> None:
        app.con.line(f"[{index}/{total}] {version}")

    count = formats.rebuild(app.settings, app.session, app.log, progress)
    app.con.window(app.tr("settings.title"), app.tr("settings.rebuilt", count=count))
    app.con.wait()


def settings_screen(app) -> None:
    tr = app.tr
    while True:
        app.con.clear()
        app.con.line(tr("settings.title"))
        options = [(str(i), f"{field[0]} = {_display(_current(app, field[2]))}")
                   for i, field in enumerate(SETTING_FIELDS)]
        options += [("rebuild", tr("settings.rebuild")), ("back", tr("ui.back"))]
        try:
            pick = app.prompt.choice(tr("settings.pick"), options)
        except Cancelled:
            return
        if pick == "back":
            return
        if pick == "rebuild":
            if app.prompt.yes_no(tr("settings.rebuild_confirm"), default=False):
                _rebuild(app)
            continue
        label, help_key, path, kind, choices = SETTING_FIELDS[int(pick)]
        _edit(app, label, help_key, path, kind, choices)


def about(app) -> None:
    app.con.clear()
    app.con.window(app.tr("about.title"), app.tr("about.text"))
    app.con.wait()


MENU = [
    ("new", "menu.new_project", ps.new_project),
    ("projects", "menu.my_projects", ps.my_projects),
    ("new_catalog", "menu.new_catalog", ps.new_catalog),
    ("catalogs", "menu.catalogs", ps.catalogs_screen),
    ("settings", "menu.settings", settings_screen),
    ("about", "menu.about", about),
]


def main_menu(app) -> int:
    while True:
        app.con.clear()
        app.con.line(app.tr("menu.title"))
        app.con.line("=" * 40)
        options = [(key, app.tr(label)) for key, label, _ in MENU]
        options.append(("exit", app.tr("menu.exit")))
        try:
            pick = app.prompt.choice(app.tr("menu.prompt"), options)
        except Cancelled:
            continue
        if pick == "exit":
            return 0
        handler = next(fn for key, _, fn in MENU if key == pick)
        app.guard(handler, app)


def _auto_build(app, name: str) -> str:
    data = projects.load_project(app.settings, name)
    with projects.open_material(app.settings, data, app.session, app.log) as reader:
        if data["material"]["type"] == "custom":
            found, detected = projects.material_license(reader)
            if not found or license_check.check(detected, data["license"]) is not None:
                raise AppError("auto.license_skipped", name=name)
        archive_format = data.get("archive_format", app.settings["defaults"]["archive_format"])
        result = projects.build_extract(app.settings, name, data, reader,
                                        archive_format, None, app.log)
    return result["output"]


def run_auto(app) -> int:
    """start.sh -s: build every project from auto_projects (or all projects) without prompts."""
    tr = app.tr
    names = list(app.settings.get("auto_projects") or [])
    if not names:
        names = [n for n, data in projects.list_projects(app.settings) if data]
    if not names:
        app.con.line(tr("auto.nothing"))
        return 1
    failures = 0
    for name in names:
        try:
            path = _auto_build(app, name)
            app.con.line(tr("auto.built", name=name, path=path))
        except Exception as exc:
            failures += 1
            reason = tr(exc.key, **exc.params) if isinstance(exc, AppError) else str(exc)
            app.log.error(f"auto build {name} failed: {reason}")
            app.con.line(tr("auto.failed", name=name, reason=reason))
    app.con.line(tr("auto.summary", ok=len(names) - failures, failed=failures))
    return 1 if failures else 0
