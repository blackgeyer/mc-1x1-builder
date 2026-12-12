"""Texture catalogs: texture_catalogs/<name>/catalog.json plus textures/ with the stored PNG files."""
import shutil
from pathlib import Path
from typing import Any

from . import fsutil, materials, validation
from .errors import AppError
from .jsonstore import load_json, save_json
from .paths import resolve
from .textures import SourceReader, matches_rule

CATALOG_FILE = "catalog.json"
TEXTURES = "textures"


def catalogs_root(settings: dict) -> Path:
    return resolve(settings["catalogs_dir"])


def catalog_dir(settings: dict, name: str) -> Path:
    return catalogs_root(settings) / name


def _save(path: Path, data: Any) -> None:
    try:
        save_json(path, data)
    except OSError as exc:
        raise AppError("error.io", path=str(path), reason=str(exc)) from exc


def list_catalogs(settings: dict) -> list[tuple[str, dict | None]]:
    root = catalogs_root(settings)
    if not root.is_dir():
        return []
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        raise AppError("error.io", path=str(root), reason=str(exc)) from exc
    result = []
    for child in children:
        if child.is_dir():
            data, _ = load_json(child / CATALOG_FILE, None)
            result.append((child.name, data if isinstance(data, dict) else None))
    return result


def load_catalog(settings: dict, name: str) -> dict:
    data, _ = load_json(catalog_dir(settings, name) / CATALOG_FILE, None)
    if not isinstance(data, dict):
        raise AppError("error.catalog_broken", name=name)
    return data


def textures_dir(settings: dict, name: str) -> Path:
    load_catalog(settings, name)
    path = catalog_dir(settings, name) / TEXTURES
    if not path.is_dir():
        raise AppError("error.catalog_broken", name=name)
    return path


def describe(settings: dict, name: str) -> dict:
    data = load_catalog(settings, name)
    files = sum(1 for p in textures_dir(settings, name).rglob("*.png") if p.is_file())
    return {"mode": data.get("mode", "empty"), "paths": data.get("paths", []), "files": files}


def _copy_textures(reader, target: Path, mode: str, paths: list[str]) -> int:
    """Copy PNG textures from the material, applying blacklist or whitelist rules."""
    copied = 0
    for rel in reader.names():
        if not (rel.startswith("assets/") and "/textures/" in rel and rel.endswith(".png")):
            continue
        listed = matches_rule(rel, paths)
        if (mode == "blacklist" and listed) or (mode == "whitelist" and not listed):
            continue
        fsutil.write_bytes(target / rel, reader.read(rel))
        copied += 1
    return copied


def create_catalog(settings: dict, data: dict, session, log) -> int:
    name = data["name"]
    error = validation.name_error(name)
    if error:
        raise AppError(error)
    root = catalog_dir(settings, name)
    if root.exists():
        raise AppError("error.catalog_exists", name=name)
    copied = 0
    try:
        fsutil.make_dir(root / TEXTURES)
        if data["mode"] != "empty":
            source = materials.resolve_source(settings, data["material"], session, log)
            with SourceReader(source) as reader:
                copied = _copy_textures(reader, root / TEXTURES, data["mode"], data.get("paths", []))
        _save(root / CATALOG_FILE, data)
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    return copied


def delete_catalog(settings: dict, name: str) -> None:
    fsutil.remove_tree(catalog_dir(settings, name))
