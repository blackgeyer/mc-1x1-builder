"""Reads a source (folder, zip, jar, tar.gz) and writes the reduced pack tree."""
import io
import json
import tarfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from . import fsutil
from .errors import AppError

RESIZE_METHODS = {
    "nearest": Image.Resampling.NEAREST,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
    "box": Image.Resampling.BOX,
    "lanczos": Image.Resampling.LANCZOS,
}


class SourceReader:
    """Read-only access to a folder, zip/jar or tar.gz through one interface."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._zip: zipfile.ZipFile | None = None
        self._tar: tarfile.TarFile | None = None
        try:
            if self.path.is_dir():
                self._names = sorted(p.relative_to(self.path).as_posix()
                                     for p in self.path.rglob("*") if p.is_file())
            elif zipfile.is_zipfile(self.path):
                self._zip = zipfile.ZipFile(self.path)
                self._names = [n for n in self._zip.namelist() if not n.endswith("/")]
            elif tarfile.is_tarfile(self.path):
                self._tar = tarfile.open(self.path)
                self._names = [m.name for m in self._tar.getmembers() if m.isfile()]
            else:
                raise AppError("error.unsupported_source", path=str(self.path))
        except (zipfile.BadZipFile, tarfile.TarError) as exc:
            raise AppError("error.corrupt_archive", path=str(self.path)) from exc
        except OSError as exc:
            raise AppError("error.io", path=str(self.path), reason=str(exc)) from exc
        self._known = set(self._names)

    def names(self) -> list[str]:
        return list(self._names)

    def has(self, name: str) -> bool:
        return name in self._known

    def read(self, name: str) -> bytes:
        try:
            if self._zip is not None:
                return self._zip.read(name)
            if self._tar is not None:
                handle = self._tar.extractfile(name)
                if handle is None:
                    raise OSError("not a regular file")
                with handle:
                    return handle.read()
            return (self.path / name).read_bytes()
        except (OSError, KeyError, zipfile.BadZipFile, tarfile.TarError) as exc:
            raise AppError("error.io", path=f"{self.path}:{name}", reason=str(exc)) from exc

    def find_license(self) -> str | None:
        """Text of LICENSE or LICENSE.txt, preferring the one closest to the root."""
        candidates = [n for n in self._names
                      if n.rsplit("/", 1)[-1].upper() in ("LICENSE", "LICENSE.TXT")]
        if not candidates:
            return None
        best = min(candidates, key=lambda n: n.count("/"))
        return self.read(best).decode("utf-8", errors="replace")

    def close(self) -> None:
        if self._zip is not None:
            self._zip.close()
        if self._tar is not None:
            self._tar.close()

    def __enter__(self) -> "SourceReader":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


@dataclass
class BuildOptions:
    compress: bool = True
    size: int = 1
    method: str = "box"
    shrink_paths: list[str] = field(default_factory=lambda: ["assets/minecraft/textures/"])
    keep: list[str] = field(default_factory=list)
    keep_font_refs: bool = True


def matches_rule(name: str, rules: list[str]) -> bool:
    """Rules ending with '/' match folder prefixes; other rules must equal the path exactly."""
    return any(name.startswith(r) if r.endswith("/") else name == r for r in rules)


def shrink_png(data: bytes, size: int, method: str) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        small = img.convert("RGBA").resize((size, size), RESIZE_METHODS[method])
    out = io.BytesIO()
    small.save(out, format="PNG")
    return out.getvalue()


def collect_font_refs(reader: SourceReader, log) -> set[str]:
    """Paths of PNG files used by bitmap font providers in assets/minecraft/font/*.json."""
    refs: set[str] = set()
    for name in reader.names():
        if not (name.startswith("assets/minecraft/font/") and name.endswith(".json")):
            continue
        try:
            data = json.loads(reader.read(name).decode("utf-8-sig"))
        except (AppError, ValueError) as exc:
            log.warning(f"cannot parse font file {name}: {exc}")
            continue
        providers = data.get("providers", []) if isinstance(data, dict) else []
        for provider in providers:
            if not isinstance(provider, dict) or provider.get("type") != "bitmap":
                continue
            ref = provider.get("file")
            if isinstance(ref, str):
                ns, path = ref.split(":", 1) if ":" in ref else ("minecraft", ref)
                refs.add(f"assets/{ns}/textures/{path}")
    return refs


def build_pack(reader: SourceReader, pack_dir: Path, opts: BuildOptions, log) -> dict[str, Any]:
    """Copy kept files, shrink matching PNGs, drop everything else. Returns counters and warnings."""
    stats: dict[str, Any] = {"kept": 0, "shrunk": 0, "dropped": 0, "warnings": []}
    font_refs = collect_font_refs(reader, log) if opts.keep_font_refs else set()
    for name in reader.names():
        if name == "pack.mcmeta":
            continue
        target = pack_dir / name
        if not opts.compress or matches_rule(name, opts.keep) or name in font_refs:
            fsutil.write_bytes(target, reader.read(name))
            stats["kept"] += 1
            continue
        if name.endswith(".png") and matches_rule(name, opts.shrink_paths):
            try:
                fsutil.write_bytes(target, shrink_png(reader.read(name), opts.size, opts.method))
                stats["shrunk"] += 1
            except (OSError, ValueError, KeyError, AppError) as exc:
                stats["warnings"].append(f"could not shrink {name}: {exc}")
            continue
        stats["dropped"] += 1
    return stats


def build_pack_mcmeta(raw: bytes | None, pack_format: Any, description: str,
                      authors: str, supported: dict | None) -> bytes:
    """Source pack.mcmeta (if any) with pack_format, description, author and supported_formats set."""
    meta: dict[str, Any] = {}
    if raw is not None:
        try:
            loaded = json.loads(raw.decode("utf-8-sig"))
            meta = loaded if isinstance(loaded, dict) else {}
        except ValueError:
            meta = {}
    pack = meta.get("pack") if isinstance(meta.get("pack"), dict) else {}
    pack["pack_format"] = pack_format
    if description:
        pack["description"] = description
    if authors:
        pack["author"] = authors
    if supported:
        pack["supported_formats"] = supported
    meta["pack"] = pack
    return json.dumps(meta, indent=2, ensure_ascii=False).encode("utf-8")