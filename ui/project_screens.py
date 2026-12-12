"""Screens for projects and texture catalogs. File work is done in core/."""
from datetime import datetime
from pathlib import Path

from core import catalogs, formats, license_check, mojang, projects, validation
from core.errors import AppError
from core.fsutil import read_bytes
from core.textures import RESIZE_METHODS, SourceReader
from ui.prompts import Cancelled

LICENSE_CODES = ["CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "CC-BY-NC-4.0",
                 "CC-BY-NC-SA-4.0", "CC-BY-ND-4.0", "ARR", "NONE", "CUSTOM"]
ARCHIVE_CHOICES = [("zip", "zip"), ("rar", "rar"), ("tar.gz", "tar.gz")]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------- shared questions ----------

def _known_releases(app) -> set[str] | None:
    try:
        manifest = mojang.load_manifest(app.session, app.settings, app.log)
    except AppError:
        app.con.line(app.tr("error.offline_versions"))
        return None
    return set(mojang.release_ids(manifest))


def _ask_version(app, default: str | None) -> str:
    releases = _known_releases(app)

    def check(value: str) -> str | None:
        if not validation.VERSION_RE.match(value):
            return "error.version_format"
        if releases is not None and value not in releases:
            return "error.version_unknown"
        return None

    return app.prompt.text(app.tr("prompt.version"), "help.version",
                           default=default or "", validator=check)


def _ask_material(app, current: dict | None) -> dict:
    tr = app.tr
    current = current or {}
    kind = app.prompt.choice(
        tr("prompt.material"),
        [("default", tr("material.default")), ("custom", tr("material.custom"))],
        "help.material", default=current.get("type"))
    if kind == "default":
        return {"type": "default", "version": _ask_version(app, current.get("version"))}

    def check(value: str) -> str | None:
        if not Path(value).is_absolute():
            return "error.material_relative"
        return None if Path(value).exists() else "error.not_found"

    path = app.prompt.text(tr("prompt.material_path"), "help.material_path",
                           default=current.get("path", ""), validator=check)
    return {"type": "custom", "path": path}


def _ask_license(app, current: str) -> str:
    return app.prompt.choice(app.tr("prompt.license"), [(c, c) for c in LICENSE_CODES],
                             "help.license", default=current)


def _ask_exceptions(app, current: list[str]) -> list[str]:
    if current and app.prompt.yes_no(app.tr("prompt.keep_items"), "help.exceptions", default=True):
        return list(current)
    return app.prompt.paths(app.tr("prompt.items_hint"), [])


def _texts_for(app, data: dict, base_texts: dict, regenerate_license: bool) -> dict:
    tr = app.tr
    texts = dict(base_texts)
    name = data.get("name", "")
    if data["license"] == "CUSTOM":
        if regenerate_license or "license" not in texts:
            texts["license"] = app.prompt.block(tr("prompt.type_text", file="LICENSE.txt"))
    elif regenerate_license or "license" not in texts:
        texts["license"] = tr("template.license", name=name,
                              authors=data.get("authors") or "-", license=data["license"])
    if "readme" not in texts:
        texts["readme"] = tr("template.readme", name=name,
                             description=data.get("description") or "-")
    return texts


def project_form(app, existing: dict | None) -> dict:
    """Ask every project field. existing=None means a new project."""
    tr = app.tr
    base = dict(existing or {})
    defaults = app.settings["defaults"]
    data = dict(base)
    if existing is None:
        data["name"] = app.prompt.text(tr("prompt.project_name"), "help.project_name",
                                       validator=validation.name_error)
    data["material"] = _ask_material(app, base.get("material"))
    data["description"] = app.prompt.text(tr("prompt.description"), "help.description",
                                          default=base.get("description", ""), allow_empty=True)
    data["authors"] = app.prompt.text(tr("prompt.authors"), "help.authors",
                                      default=base.get("authors", defaults["author"]),
                                      allow_empty=True)
    old_license = base.get("license")
    data["license"] = _ask_license(app, base.get("license", defaults["license"]))

    data["compress"] = app.prompt.yes_no(tr("prompt.compress"), "help.compress",
                                         default=base.get("compress", defaults["compress"]))
    if data["compress"]:
        data["size"] = app.prompt.integer(tr("prompt.compress_to"), "help.compress_to", 1, 256,
                                          default=base.get("size", defaults["size"]))
        data["method"] = app.prompt.choice(
            tr("prompt.method"), [(m, m) for m in RESIZE_METHODS], "help.method",
            default=base.get("method", defaults["method"]))
    else:
        data["size"] = base.get("size", defaults["size"])
        data["method"] = base.get("method", defaults["method"])

    data["exceptions"] = _ask_exceptions(app, base.get("exceptions", []))

    app.con.line(tr("prompt.pack_hint"))
    for line in formats.table_lines():
        app.con.line("  " + line)
    suggested = None
    if data["material"]["type"] == "default":
        suggested, _ = formats.suggest(data["material"]["version"], app.settings)
    data["pack_format"] = app.prompt.integer(tr("prompt.pack_format"), "help.pack_format", 0, 1000,
                                             default=base.get("pack_format", suggested))

    data["texts"] = _texts_for(app, data, dict(base.get("texts") or {}),
                               existing is None or old_license != data["license"])
    return data


def _pass_or_undo(app, title_key: str, body: str) -> bool:
    choice = app.prompt.message_box(app.tr(title_key), body,
                                    [("undo", app.tr("ui.undo")), ("pass", app.tr("ui.pass"))])
    return choice == "pass"


def _license_ok(app, data: dict, reader: SourceReader) -> bool:
    """Custom materials only: warn when LICENSE.txt is missing or incompatible."""
    if data["material"]["type"] != "custom":
        return True
    found, detected = projects.material_license(reader)
    if not found:
        return _pass_or_undo(app, "license.missing_title", app.tr("license.missing_text"))
    reason = license_check.check(detected, data["license"])
    if reason is None:
        return True
    body = f"{app.tr('license.incompatible_text')}\n\n{app.tr('license.reason.' + reason)}"
    return _pass_or_undo(app, "license.incompatible_title", body)


def _ask_password(app, archive_format: str) -> str | None:
    if archive_format == "tar.gz":
        app.con.line(app.tr("error.tar_password"))
        return None
    if not app.prompt.yes_no(app.tr("prompt.encrypt"), "help.encrypt", default=False):
        return None
    return app.prompt.password(app.tr("prompt.password"))


# ---------- projects ----------

def new_project(app) -> None:
    tr = app.tr
    app.con.clear()
    app.con.line(tr("project.new_title"))
    data = project_form(app, None)
    data.update({
        "icon": None,
        "extra_files": [],
        "archive_format": app.settings["defaults"]["archive_format"],
        "created": _now(),
    })
    if data["material"]["type"] == "custom":
        with projects.open_material(app.settings, data, app.session, app.log) as reader:
            if not _license_ok(app, data, reader):
                app.con.window(tr("project.new_title"), tr("project.cancelled"))
                app.con.wait()
                return
    projects.create_project(app.settings, data)
    app.con.window(tr("project.new_title"), tr("project.created", name=data["name"]))
    app.con.wait()


def my_projects(app) -> None:
    tr = app.tr
    while True:
        app.con.clear()
        entries = projects.list_projects(app.settings)
        if not entries:
            app.con.window(tr("projects.title"), tr("projects.empty"))
            app.con.wait()
            return
        app.con.line(tr("projects.title"))
        options = [(name, name if data else f"{name} [{tr('error.project_broken', name=name)}]")
                   for name, data in entries]
        options.append(("", tr("ui.back")))
        try:
            pick = app.prompt.choice("", options)
        except Cancelled:
            return
        if not pick:
            return
        app.guard(project_menu, app, pick)


def project_menu(app, name: str) -> None:
    tr = app.tr
    while True:
        app.con.clear()
        app.con.line(tr("project.menu_title", name=name))
        options = [
            ("extract", tr("project.extract")),
            ("replace", tr("project.replace")),
            ("archive", tr("project.archive")),
            ("settings", tr("project.settings")),
            ("delete", tr("project.delete")),
            ("back", tr("ui.back")),
        ]
        try:
            action = app.prompt.choice("", options)
        except Cancelled:
            return
        if action == "back":
            return
        if action == "delete":
            if app.guard(_delete, app, name):
                return
            continue
        handlers = {"extract": extract, "replace": replace,
                    "archive": archive, "settings": project_settings}
        app.guard(handlers[action], app, name)


def _delete(app, name: str) -> bool:
    tr = app.tr
    typed = app.prompt.text(tr("prompt.type_name_to_delete", name=name), "help.delete")
    if typed != name:
        app.con.line(tr("ui.cancelled"))
        app.con.wait()
        return False
    projects.delete_project(app.settings, name)
    app.con.window(tr("project.menu_title", name=name), tr("project.deleted", name=name))
    app.con.wait()
    return True


def _render_text(app, data: dict, key: str) -> str:
    if key == "license":
        return app.tr("template.license", name=data.get("name", ""),
                      authors=data.get("authors") or "-", license=data.get("license", "NONE"))
    return app.tr("template.readme", name=data.get("name", ""),
                  description=data.get("description") or "-")


def _file_check(value: str) -> str | None:
    return None if Path(value).is_file() else "error.not_found"


def _edit_text(app, data: dict, texts: dict, key: str, file_label: str) -> None:
    tr = app.tr
    has = key in texts
    options = []
    if has:
        options.append(("keep", tr("extract.keep")))
    options += [
        ("template", tr("extract.use_template")),
        ("type", tr("extract.type_text")),
        ("file", tr("extract.load_file")),
        ("skip", tr("ui.skip")),
    ]
    action = app.prompt.choice(tr("prompt.text_source", file=file_label), options,
                               "help.extract_texts", default="keep" if has else None)
    if action == "keep":
        return
    if action == "template":
        texts[key] = _render_text(app, data, key)
    elif action == "type":
        texts[key] = app.prompt.block(tr("prompt.type_text", file=file_label))
    elif action == "file":
        path = app.prompt.text(tr("prompt.path_to_file"), "help.extract_texts",
                               validator=_file_check)
        texts[key] = read_bytes(Path(path)).decode("utf-8", errors="replace")
    else:
        texts.pop(key, None)


def _edit_pack_fields(app, data: dict) -> None:
    tr = app.tr
    data["pack_format"] = app.prompt.integer(tr("prompt.pack_format"), "help.pack_format",
                                             0, 1000, default=data.get("pack_format"))
    data["description"] = app.prompt.text(tr("prompt.description"), "help.description",
                                          default=data.get("description", ""), allow_empty=True)
    data["authors"] = app.prompt.text(tr("prompt.authors"), "help.authors",
                                      default=data.get("authors", ""), allow_empty=True)


def _ask_icon(app, current: str | None) -> str | None:
    tr = app.tr
    if current:
        app.con.line(tr("prompt.current_items", items=current))

    def check(value: str) -> str | None:
        if Path(value).suffix.lower() not in (".png", ".svg"):
            return "error.icon_type"
        return None if Path(value).is_file() else "error.not_found"

    value = app.prompt.text(tr("prompt.icon"), "help.icon", validator=check, allow_empty=True)
    if not value:
        return current
    if value.lower().endswith(".svg"):
        app.con.line(tr("extract.icon_svg_warning"))
    return str(Path(value).resolve())


def _ask_extra_files(app, current: list[str]) -> list[str]:
    items = list(current)
    for item in items:
        app.con.line(f"  + {item}")
    while True:
        value = app.prompt.text(app.tr("prompt.add_file"), "help.extra_files",
                                validator=_file_check, allow_empty=True)
        if not value:
            return items
        full = str(Path(value).resolve())
        items.append(full)
        app.con.line(app.tr("extract.file_added", file=full))


def extract(app, name: str) -> None:
    tr = app.tr
    data = projects.load_project(app.settings, name)
    app.con.clear()
    app.con.line(tr("extract.title", name=name))
    with projects.open_material(app.settings, data, app.session, app.log) as reader:
        if not _license_ok(app, data, reader):
            app.con.window(tr("extract.title", name=name), tr("extract.cancelled"))
            app.con.wait()
            return
        texts = dict(data.get("texts") or {})
        _edit_text(app, data, texts, "license", "LICENSE.txt")
        _edit_text(app, data, texts, "readme", "README.md")
        data["texts"] = texts
        if app.prompt.yes_no(tr("extract.edit_pack_fields"), "help.pack_format", default=False):
            _edit_pack_fields(app, data)
        data["icon"] = _ask_icon(app, data.get("icon"))
        data["extra_files"] = _ask_extra_files(app, data.get("extra_files") or [])
        archive_format = app.prompt.choice(
            tr("prompt.archive_format"), ARCHIVE_CHOICES, "help.archive_format",
            default=data.get("archive_format", app.settings["defaults"]["archive_format"]))
        data["archive_format"] = archive_format
        password = _ask_password(app, archive_format)
        projects.save_project(app.settings, name, data)
        app.con.line(tr("extract.building"))
        result = projects.build_extract(app.settings, name, data, reader,
                                        archive_format, password, app.log)
    lines = [
        tr("project.extracted", path=result["output"]),
        tr("project.stats", kept=result["kept"], shrunk=result["shrunk"],
           dropped=result["dropped"], fmt=result["pack_format"], source=result["source"]),
        *result["warnings"],
    ]
    app.con.window(tr("extract.title", name=name), "\n".join(lines))
    app.con.wait()


def _archive_check(value: str) -> str | None:
    path = Path(value)
    if not path.is_absolute():
        return "error.material_relative"
    if not path.is_file():
        return "error.not_found"
    if not path.name.lower().endswith((".zip", ".jar", ".tar.gz")):
        return "error.archive_type"
    return None


def _pick_catalog(app) -> str | None:
    entries = catalogs.list_catalogs(app.settings)
    if not entries:
        raise AppError("error.no_catalogs")
    options = [(n, n) for n, data in entries if data]
    if not options:
        raise AppError("error.catalog_broken", name=entries[0][0])
    options.append(("", app.tr("ui.back")))
    return app.prompt.choice(app.tr("catalogs.pick"), options) or None


def replace(app, name: str) -> None:
    tr = app.tr
    data = projects.load_project(app.settings, name)
    source_kind = app.prompt.choice(
        tr("prompt.replace_source"),
        [("disk", tr("replace.from_disk")), ("catalog", tr("replace.from_catalog"))],
        "help.replace")
    if source_kind == "disk":
        path = app.prompt.text(tr("prompt.archive_path"), "help.replace", validator=_archive_check)
        source = SourceReader(Path(path))
    else:
        catalog = _pick_catalog(app)
        if catalog is None:
            return
        source = SourceReader(catalogs.textures_dir(app.settings, catalog))
    with source:
        with projects.open_material(app.settings, data, app.session, app.log) as material:
            material_names = set(material.names())
        matched, skipped = projects.replace_textures(app.settings, name, source, material_names)
    app.con.window(tr("project.menu_title", name=name),
                   tr("project.replace_done", matched=matched, skipped=skipped))
    app.con.wait()


def archive(app, name: str) -> None:
    tr = app.tr
    data = projects.load_project(app.settings, name)
    archive_format = app.prompt.choice(
        tr("prompt.archive_format"), ARCHIVE_CHOICES, "help.archive_format",
        default=data.get("archive_format", app.settings["defaults"]["archive_format"]))
    password = _ask_password(app, archive_format)
    path = projects.archive_project(app.settings, name, archive_format, password)
    app.con.window(tr("project.menu_title", name=name), tr("project.archived", path=str(path)))
    app.con.wait()


def project_settings(app, name: str) -> None:
    tr = app.tr
    data = projects.load_project(app.settings, name)
    app.con.clear()
    app.con.line(tr("project.menu_title", name=name))
    updated = project_form(app, data)
    if updated["material"]["type"] == "custom":
        with projects.open_material(app.settings, updated, app.session, app.log) as reader:
            if not _license_ok(app, updated, reader):
                app.con.window(tr("project.menu_title", name=name), tr("project.cancelled"))
                app.con.wait()
                return
    projects.save_project(app.settings, name, updated)
    app.con.window(tr("project.menu_title", name=name), tr("project.saved"))
    app.con.wait()


# ---------- texture catalogs ----------

def new_catalog(app) -> None:
    tr = app.tr
    app.con.clear()
    app.con.line(tr("catalog.new_title"))
    name = app.prompt.text(tr("prompt.catalog_name"), "help.catalog_name",
                           validator=validation.name_error)
    mode = app.prompt.choice(
        tr("prompt.catalog_mode"),
        [("empty", tr("catalog.mode_empty")),
         ("blacklist", tr("catalog.mode_blacklist")),
         ("whitelist", tr("catalog.mode_whitelist"))],
        "help.catalog_mode")
    data: dict = {"name": name, "mode": mode, "paths": [], "created": _now()}
    if mode != "empty":
        data["material"] = _ask_material(app, None)
        data["paths"] = app.prompt.paths(tr("prompt.items_hint"), [])
    copied = catalogs.create_catalog(app.settings, data, app.session, app.log)
    app.con.window(tr("catalog.new_title"),
                   f"{tr('catalog.created', name=name)}\n{tr('catalog.copied', count=copied)}")
    app.con.wait()


def catalogs_screen(app) -> None:
    tr = app.tr
    while True:
        app.con.clear()
        entries = catalogs.list_catalogs(app.settings)
        if not entries:
            app.con.window(tr("catalogs.title"), tr("catalogs.empty"))
            app.con.wait()
            return
        app.con.line(tr("catalogs.title"))
        options = [(n, n if d else f"{n} [{tr('error.catalog_broken', name=n)}]")
                   for n, d in entries]
        options.append(("", tr("ui.back")))
        try:
            pick = app.prompt.choice("", options)
        except Cancelled:
            return
        if not pick:
            return
        app.guard(catalog_menu, app, pick)


def catalog_menu(app, name: str) -> None:
    tr = app.tr
    while True:
        app.con.clear()
        app.con.line(tr("catalogs.actions", name=name))
        try:
            action = app.prompt.choice("", [
                ("view", tr("catalogs.view")),
                ("delete", tr("catalogs.delete")),
                ("back", tr("ui.back")),
            ])
        except Cancelled:
            return
        if action == "back":
            return
        if action == "view":
            info = catalogs.describe(app.settings, name)
            body = "\n".join([
                f"{tr('catalogs.info_mode')}: {tr('catalog.mode_' + info['mode'])}",
                f"{tr('catalogs.info_files')}: {info['files']}",
                f"{tr('catalogs.info_items')}: {', '.join(info['paths']) or '-'}",
            ])
            app.con.window(tr("catalogs.actions", name=name), body)
            app.con.wait()
        elif action == "delete" and app.prompt.yes_no(
                tr("catalogs.confirm_delete", name=name), default=False):
            catalogs.delete_catalog(app.settings, name)
            app.con.window(tr("catalogs.actions", name=name), tr("catalogs.deleted", name=name))
            app.con.wait()
            return
