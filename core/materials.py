"""Turns a material (Default = Mojang client.jar, Custom = path on disk) into a readable source."""
from pathlib import Path

from . import mojang
from .errors import AppError


def resolve_source(settings: dict, material: dict, session, log) -> Path:
    if material.get("type") == "default":
        manifest = mojang.load_manifest(session, settings, log)
        return mojang.client_jar(session, material["version"], manifest, settings, log)
    raw = material.get("path") or ""
    if not raw or not Path(raw).exists():
        raise AppError("error.material_missing", path=raw)
    return Path(raw)
