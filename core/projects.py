"""Projects: my_projects/<name>/project.json, overrides/ for replaced textures, build/ for extract output."""
import shutil
import tempfile
from pathlib import Path
from typing import Any

from . import archiver, formats, fsutil, license_check, materials, mojang, validation
from .errors import AppError
from .jsonstore import load_json, save_json
from .paths import resolve
from .textures import BuildOptions, SourceReader, build_pack, build_pack_mcmeta

PROJECT_FILE = "project.json"
OVERRIDES = "overrides"
BUILD = "build"
LICENSE_NAME = "LICENSE.txt"
README_NAME = "README.md"


class OverlayReader:
    """Reads replaced textures from overrides/ first, then falls back to the material."""

    def __init__(self, base: SourceReader, overlay: Path):
        self.base = base
        self.path = base.path
        self._overrides: dict[str, Path] = {}
        if overlay.is_dir():
            for item in overlay.rglob("*"):
                if item.is_file():
                    self._overrides[item.relative_to(overlay).as_posix()] = item
        self._names = sorted(set(base.names()) | set(self._overrides))
        self._known = set(self._names)

    def names(self) -> list[str]:
        return list(self._names)

    def has(self, name: str) -> bool:
        return name in self._known

    def read(self, name: str) -> bytes:
        if name in self._overrides:
            return fsutil.read_bytes(self._overrides[name])
        return self.base.read(name)

    def find_license(self) -> str | None:
        return self.base.find_license()


def projects_root(settings: dict) -> Path:
    return resolve(settings["projects_dir"])


def project_dir(settings: dict, name: str) -> Path:
    return projects_root(settings) / name


def _save(path: Path, data: Any) -> None:
    try:
        save_json(path, data)
    except OSError as exc:
        raise AppError("error.io", path=str(path), reason=str(exc)) from exc


def list_projects(settings: dict) -> list[tuple[str, dict | None]]:
    root = projects_root(settings)
    if not root.is_dir():
        return []
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        raise AppError("error.io", path=str(root), reason=str(exc)) from exc
    result = []
    for child in children:
        if child.is_dir():
            data, _ = load_json(child / PROJECT_FILE, None)
            result.append((child.name, data if isinstance(data, dict) else None))
    return result


def load_project(settings: dict, name: str) -> dict:
    data, _ = load_json(project_dir(settings, name) / PROJECT_FILE, None)
    if not isinstance(data, dict):
        raise AppError("error.project_broken", name=name)
    return data


def save_project(settings: dict, name: str, data: dict) -> None:
    _save(project_dir(settings, name) / PROJECT_FILE, data)


def create_project(settings: dict, data: dict) -> None:
    name = data["name"]
    error = validation.name_error(name)
    if error:
        raise AppError(error)
    target = project_dir(settings, name)
    if target.exists():
        raise AppError("error.project_exists", name=name)
    fsutil.make_dir(target / OVERRIDES)
    save_project(settings, name, data)


def delete_project(settings: dict, name: str) -> None:
    fsutil.remove_tree(project_dir(settings, name))


def open_material(settings: dict, data: dict, session, log) -> SourceReader:
    """Open the project material. For Default, also record the pack_format found in client.jar."""
    material = data["material"]
    source = materials.resolve_source(settings, material, session, log)
    if material["type"] == "default":
        jar_format = mojang.pack_format_from_jar(source)
        if jar_format is not None:
            formats.record(material["version"], jar_format, "client.jar")
    return SourceReader(source)


def material_license(reader) -> tuple[bool, str | None]:
    """Return (found, detected). found is False when LICENSE.txt is missing."""
    text = reader.find_license()
    if text is None:
        return False, None
    return True, license_check.detect(text)


def replace_textures(settings: dict, name: str, source, material_names: set[str]) -> tuple[int, int]:
    """Copy PNG textures whose path exists in the material into overrides/. Return (matched, skipped)."""
    target = project_dir(settings, name) / OVERRIDES
    matched = skipped = 0
    for rel in source.names():
        if not (rel.endswith(".png") and "textures/" in rel):
            continue
        if rel in material_names:
            fsutil.write_bytes(target / rel, source.read(rel))
            matched += 1
        else:
            skipped += 1
    return matched, skipped


def _pack_format(settings: dict, data: dict, reader: SourceReader) -> tuple[Any, str]:
    material = data["material"]
    if material["type"] == "default":
        if settings["defaults"]["prefer_jar_pack_format"]:
            jar_format = mojang.pack_format_from_jar(reader.path)
            if jar_format is not None:
                return jar_format, "client.jar"
        if data.get("pack_format") is not None:
            return data["pack_format"], "project"
        value, source = formats.suggest(material["version"], settings)
        if value is not None:
            return value, source
        return 0, "fallback"
    if data.get("pack_format") is not None:
        return data["pack_format"], "project"
    return 0, "fallback"


def _write_text_files(pack_dir: Path, data: dict) -> None:
    texts = data.get("texts") or {}
    if texts.get("license") is not None:
        fsutil.write_bytes(pack_dir / LICENSE_NAME, texts["license"].encode("utf-8"))
    if texts.get("readme") is not None:
        fsutil.write_bytes(pack_dir / README_NAME, texts["readme"].encode("utf-8"))


def _write_icon_and_extras(pack_dir: Path, data: dict) -> list[str]:
    warnings: list[str] = []
    icon = data.get("icon")
    if icon:
        source = Path(icon)
        if source.is_file():
            target = "pack.png" if source.suffix.lower() == ".png" else "icon.svg"
            fsutil.write_bytes(pack_dir / target, fsutil.read_bytes(source))
        else:
            warnings.append(f"icon not found: {source}")
    for item in data.get("extra_files") or []:
        source = Path(item)
        if source.is_file():
            fsutil.write_bytes(pack_dir / source.name, fsutil.read_bytes(source))
        else:
            warnings.append(f"extra file not found: {source}")
    return warnings


def build_extract(settings: dict, name: str, data: dict, reader: SourceReader,
                  archive_format: str, password: str | None, log,
                  output_stem: str | None = None) -> dict[str, Any]:
    """Build the pack into my_projects/<name>/build/ and return a result summary."""
    defaults = settings["defaults"]
    overlay = OverlayReader(reader, project_dir(settings, name) / OVERRIDES)
    options = BuildOptions(
        compress=bool(data.get("compress", defaults["compress"])),
        size=int(data.get("size", defaults["size"])),
        method=str(data.get("method", defaults["method"])),
        shrink_paths=list(defaults["shrink_paths"]),
        keep=list(data.get("exceptions") or []),
        keep_font_refs=bool(defaults["keep_font_refs"]),
    )
    pack_format, source = _pack_format(settings, data, reader)
    build_dir = project_dir(settings, name) / BUILD
    work = Path(tempfile.mkdtemp(prefix=f"mctc_{name}_"))
    try:
        pack_dir = work / "pack"
        pack_dir.mkdir()
        stats = build_pack(overlay, pack_dir, options, log)
        raw = overlay.read("pack.mcmeta") if overlay.has("pack.mcmeta") else None
        fsutil.write_bytes(pack_dir / "pack.mcmeta", build_pack_mcmeta(
            raw, pack_format, data.get("description", ""), data.get("authors", ""),
            defaults["supported_formats"]))
        _write_text_files(pack_dir, data)
        warnings = list(stats["warnings"]) + _write_icon_and_extras(pack_dir, data)
        output = build_dir / f"{output_stem or name}{archiver.extension(archive_format)}"
        archiver.create(pack_dir, output, archive_format, password)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {
        "output": str(output),
        "kept": stats["kept"],
        "shrunk": stats["shrunk"],
        "dropped": stats["dropped"],
        "pack_format": pack_format,
        "source": source,
        "warnings": warnings,
    }


def archive_project(settings: dict, name: str, archive_format: str, password: str | None) -> Path:
    """Pack the whole project folder (without build/) into archives/."""
    output = resolve(settings["archives_dir"]) / f"{name}{archiver.extension(archive_format)}"
    archiver.create(project_dir(settings, name), output, archive_format, password, exclude=(BUILD,))
    return output
