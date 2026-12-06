#!/usr/bin/env python3
"""
Builds resource packs from Mojang client.jar files. Every behaviour is set in config.yml.

- Downloads client.jar from the Mojang manifest (SHA-1 verified, cached)
- 'keep': exact file paths or folder prefixes (ending with '/') copied unmodified
- 'shrink': folder prefixes whose PNG files are resized to 'resize' size
- 'keep_font_refs': PNG files used by bitmap font providers are copied unmodified
- Everything else is dropped
- Writes pack.mcmeta, optional license and README, then the archive
- Writes a report to the folder set in paths.reports
"""

import hashlib
import io
import json
import logging
import shutil
import sys
import tarfile
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
import yaml
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.yml"
PACK_MCMETA = "pack.mcmeta"
FONT_JSON_PREFIX = "assets/minecraft/font/"
DEFAULT_SHRINK = ["assets/minecraft/textures/"]

RESIZE_METHODS = {
    "nearest": Image.Resampling.NEAREST,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
    "box": Image.Resampling.BOX,
    "lanczos": Image.Resampling.LANCZOS,
}
ARCHIVE_EXTENSIONS = {"zip": ".zip", "tar.gz": ".tar.gz"}


@dataclass
class Settings:
    raw: dict[str, Any]
    versions: list[str]
    cache_dir: Path
    output_dir: Path
    reports_dir: Path
    archive_format: str
    name_template: str
    manifest_url: str
    timeout_s: float
    retries: int
    user_agent: str
    keep: list[str]
    keep_font_refs: bool
    shrink: list[str]
    resize_size: tuple[int, int]
    resize_method: Any
    pack_author: str
    pack_description: str
    supported_formats: dict[str, Any]
    prefer_jar_pack_format: bool
    pack_format_ranges: list[tuple[str, Any]]
    license_text: str | None
    license_name: str
    readme_text: str | None
    readme_name: str


@dataclass
class VersionResult:
    version: str
    status: str = "pending"  # ok | failed
    error: str | None = None
    jar_size_mb: float = 0.0
    kept: int = 0
    shrunk: int = 0
    dropped: int = 0
    pack_format: Any = None
    pack_format_source: str = ""
    output_file: str | None = None
    output_size_mb: float = 0.0
    duration_s: float = 0.0
    warnings: list[str] = field(default_factory=list)


# ---------- logging ----------

def make_logger() -> logging.Logger:
    logger = logging.getLogger("build_packs")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S")
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    logger.addHandler(console)
    return logger


def add_file_log(log: logging.Logger, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(path, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S"))
    log.addHandler(fh)


# ---------- config ----------

def _path_list(value: Any, key: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"'{key}' must be a list")
    return [str(p).strip().replace("\\", "/").lstrip("/") for p in value if str(p).strip()]


def _section(cfg: dict, key: str) -> dict:
    value = cfg.get(key) or {}
    if not isinstance(value, dict):
        raise ValueError(f"'{key}' must be a mapping")
    return value


def _text_source(section: dict, key: str) -> str | None:
    """Текст секции: из file (если задан) или из text. None, если секция выключена."""
    if not section.get("enabled", True):
        return None
    file_value = section.get("file")
    if file_value:
        path = (BASE_DIR / str(file_value)).resolve()
        if not path.exists():
            raise FileNotFoundError(f"{key}.file not found: {path}")
        return path.read_text(encoding="utf-8")
    if section.get("text") is None:
        raise ValueError(f"'{key}' is enabled but has neither 'file' nor 'text'")
    return str(section["text"])


def load_settings() -> Settings:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"config.yml not found at {CONFIG_PATH}")
    with CONFIG_PATH.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    raw_versions = cfg.get("versions")
    if not isinstance(raw_versions, list) or not raw_versions:
        raise ValueError("config.yml must contain a non-empty 'versions' list")
    versions: list[str] = []
    for v in raw_versions:
        v = str(v).strip()
        if v and v not in versions:
            versions.append(v)

    archive = _section(cfg, "archive")
    name_template = str(archive.get("name_template", "libre1x1_{version}.zip"))
    if "{version}" not in name_template:
        raise ValueError("archive.name_template must contain {version}")
    ext_in_name = next((fmt for fmt, ext in ARCHIVE_EXTENSIONS.items()
                        if name_template.endswith(ext)), None)
    if ext_in_name is None:
        raise ValueError("archive.name_template must end with .zip or .tar.gz")
    if archive.get("format") is not None:
        declared = str(archive["format"]).strip().lower()
        if declared not in ARCHIVE_EXTENSIONS:
            raise ValueError(f"archive.format must be zip or tar.gz, got '{declared}'")
        if declared != ext_in_name:
            raise ValueError(
                f"archive.format is '{declared}' but name_template ends with "
                f"'{ARCHIVE_EXTENSIONS[ext_in_name]}'"
            )
    paths = _section(cfg, "paths")
    net = _section(cfg, "network")
    pack = _section(cfg, "pack")
    resize = _section(cfg, "resize")
    lic = _section(cfg, "license")
    rd = _section(cfg, "readme")

    method_name = str(resize.get("method", "box")).lower()
    if method_name not in RESIZE_METHODS:
        raise ValueError(f"resize.method must be one of {list(RESIZE_METHODS)}")

    shrink = _path_list(cfg.get("shrink"), "shrink") or DEFAULT_SHRINK

    return Settings(
        raw=cfg,
        versions=versions,
        cache_dir=BASE_DIR / str(paths.get("cache", "cache")),
        output_dir=BASE_DIR / str(paths.get("output", "output")),
        reports_dir=BASE_DIR / str(paths.get("reports", "reports")),
        archive_format=ext_in_name,
        name_template=name_template,
        manifest_url=str(net.get("manifest_url")),
        timeout_s=float(net.get("timeout_s", 60)),
        retries=int(net.get("retries", 3)),
        user_agent=str(net.get("user_agent", "pack-builder/1.0")),
        keep=_path_list(cfg.get("keep"), "keep"),
        keep_font_refs=bool(cfg.get("keep_font_refs", True)),
        shrink=shrink,
        resize_size=(int(resize.get("width", 1)), int(resize.get("height", 1))),
        resize_method=RESIZE_METHODS[method_name],
        pack_author=str(pack.get("author", "")),
        pack_description=str(pack.get("description", "")),
        supported_formats=dict(pack.get("supported_formats") or {}),
        prefer_jar_pack_format=bool(pack.get("prefer_jar_pack_format", True)),
        pack_format_ranges=[(str(i[0]), i[1]) for i in (cfg.get("pack_format_ranges") or [])],
        license_text=_text_source(lic, "license"),
        license_name=str(lic.get("archive_name", "license.txt")),
        readme_text=_text_source(rd, "readme"),
        readme_name=str(rd.get("archive_name", "README.md")),
    )


# ---------- helpers ----------

def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split("."))


def pack_format_for(version: str, ranges: list[tuple[str, Any]]) -> Any:
    key = _version_key(version)
    found = None
    for start, fmt in ranges:
        if _version_key(start) <= key:
            found = fmt
        else:
            break
    return found


def matches_rule(name: str, rules: list[str]) -> bool:
    for rule in rules:
        if rule.endswith("/"):
            if name.startswith(rule):
                return True
        elif name == rule:
            return True
    return False


def resource_to_path(ref: str) -> str:
    """'minecraft:font/ascii.png' -> 'assets/minecraft/textures/font/ascii.png'"""
    namespace, path = ref.split(":", 1) if ":" in ref else ("minecraft", ref)
    return f"assets/{namespace}/textures/{path}"


def http_get(session: requests.Session, url: str, s: Settings, log: logging.Logger) -> bytes:
    last_error: Exception | None = None
    for attempt in range(1, s.retries + 1):
        try:
            resp = session.get(url, timeout=s.timeout_s)
            resp.raise_for_status()
            return resp.content
        except requests.RequestException as e:
            last_error = e
            log.warning(f"GET {url} failed (attempt {attempt}/{s.retries}): {e}")
            time.sleep(2 * attempt)
    raise RuntimeError(f"Failed to GET {url}: {last_error}")


def sha1_of(path: Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_client_jar(session: requests.Session, version: str, manifest: dict,
                        s: Settings, log: logging.Logger) -> Path:
    entry = next((e for e in manifest.get("versions", []) if e.get("id") == version), None)
    if entry is None:
        raise ValueError(f"Version '{version}' not found in Mojang manifest")
    version_json = json.loads(http_get(session, entry["url"], s, log))
    client = version_json["downloads"]["client"]
    expected_sha1, expected_size, url = client["sha1"], client["size"], client["url"]

    s.cache_dir.mkdir(parents=True, exist_ok=True)
    jar_path = s.cache_dir / f"{version}_client.jar"
    if jar_path.exists():
        if sha1_of(jar_path) == expected_sha1:
            log.info(f"[{version}] client.jar already cached and verified")
            return jar_path
        log.warning(f"[{version}] cached client.jar has wrong SHA-1, re-downloading")
        jar_path.unlink()

    log.info(f"[{version}] downloading client.jar ({expected_size / 1024 / 1024:.1f} MB)")
    jar_path.write_bytes(http_get(session, url, s, log))
    actual = sha1_of(jar_path)
    if actual != expected_sha1:
        jar_path.unlink()
        raise RuntimeError(f"SHA-1 mismatch for {version}: expected {expected_sha1}, got {actual}")
    log.info(f"[{version}] download verified (SHA-1 OK)")
    return jar_path


def shrink_image(data: bytes, size: tuple[int, int], method: Any) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        small = img.convert("RGBA").resize(size, method)
    out = io.BytesIO()
    small.save(out, format="PNG")
    return out.getvalue()


def collect_font_refs(jar: zipfile.ZipFile, names: list[str], result: VersionResult,
                      log: logging.Logger) -> set[str]:
    refs: set[str] = set()
    for name in names:
        if not (name.startswith(FONT_JSON_PREFIX) and name.endswith(".json")):
            continue
        try:
            data = json.loads(jar.read(name).decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            result.warnings.append(f"Cannot parse font json {name}: {e}")
            continue
        for provider in data.get("providers", []):
            if isinstance(provider, dict) and provider.get("type") == "bitmap":
                f = provider.get("file")
                if isinstance(f, str):
                    refs.add(resource_to_path(f))
    log.debug(f"[{result.version}] font texture references: {len(refs)}")
    return refs


def build_pack_mcmeta(raw: bytes | None, version: str, s: Settings,
                      result: VersionResult) -> bytes:
    meta: dict[str, Any] = {}
    if raw is not None:
        try:
            meta = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            result.warnings.append(f"pack.mcmeta in jar is invalid JSON ({e})")
            meta = {}

    pack = meta.setdefault("pack", {})
    jar_fmt = pack.get("pack_format")
    table_fmt = pack_format_for(version, s.pack_format_ranges)

    if s.prefer_jar_pack_format and jar_fmt is not None:
        pack["pack_format"], result.pack_format_source = jar_fmt, "jar"
    elif table_fmt is not None:
        pack["pack_format"], result.pack_format_source = table_fmt, "table"
    elif jar_fmt is not None:
        pack["pack_format"], result.pack_format_source = jar_fmt, "jar (no table entry)"
    else:
        pack["pack_format"], result.pack_format_source = 0, "fallback 0"
        result.warnings.append(f"No pack_format for {version}, using 0")

    result.pack_format = pack["pack_format"]
    if s.supported_formats:
        pack["supported_formats"] = s.supported_formats
    if s.pack_description:
        pack["description"] = s.pack_description
    if s.pack_author:
        pack["author"] = s.pack_author
    return json.dumps(meta, indent=2, ensure_ascii=False).encode("utf-8")


def process_jar(jar_path: Path, pack_dir: Path, version: str, s: Settings,
                result: VersionResult, log: logging.Logger) -> None:
    with zipfile.ZipFile(jar_path) as jar:
        names = jar.namelist()
        raw_mcmeta = jar.read(PACK_MCMETA) if PACK_MCMETA in names else None
        (pack_dir / PACK_MCMETA).write_bytes(build_pack_mcmeta(raw_mcmeta, version, s, result))

        font_refs = collect_font_refs(jar, names, result, log) if s.keep_font_refs else set()

        for name in names:
            if name.endswith("/") or name == PACK_MCMETA:
                continue
            target = pack_dir / name

            # 1. keep: копируем как есть (имеет приоритет над shrink)
            # 2. PNG шрифтов из bitmap-провайдеров (если включено)
            if matches_rule(name, s.keep) or name in font_refs:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(jar.read(name))
                result.kept += 1
                continue

            # 3. shrink: PNG уменьшаем
            if name.endswith(".png") and matches_rule(name, s.shrink):
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(shrink_image(jar.read(name), s.resize_size, s.resize_method))
                    result.shrunk += 1
                except Exception as e:
                    result.warnings.append(f"Failed to shrink {name}: {e}")
                    log.debug(f"[{version}] shrink error for {name}: {e}")
                continue

            # 4. Всё остальное отбрасываем
            result.dropped += 1


def write_archive(pack_dir: Path, output_file: Path, fmt: str) -> None:
    files = sorted(p for p in pack_dir.rglob("*") if p.is_file())
    if fmt == "zip":
        with zipfile.ZipFile(output_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in files:
                zf.write(p, arcname=p.relative_to(pack_dir).as_posix())
    else:
        with tarfile.open(output_file, "w:gz") as tar:
            for p in files:
                tar.add(p, arcname=p.relative_to(pack_dir).as_posix(), recursive=False)


def process_version(session: requests.Session, version: str, manifest: dict,
                    s: Settings, log: logging.Logger) -> VersionResult:
    result = VersionResult(version=version)
    start = time.monotonic()
    log.info(f"[{version}] ===== start =====")
    work_dir = Path(tempfile.mkdtemp(prefix=f"pack_{version}_"))
    try:
        jar_path = download_client_jar(session, version, manifest, s, log)
        result.jar_size_mb = jar_path.stat().st_size / 1024 / 1024

        pack_dir = work_dir / "pack"
        pack_dir.mkdir()
        log.info(f"[{version}] processing textures")
        process_jar(jar_path, pack_dir, version, s, result, log)

        if s.license_text is not None:
            (pack_dir / s.license_name).write_text(s.license_text, encoding="utf-8")
        if s.readme_text is not None:
            (pack_dir / s.readme_name).write_text(s.readme_text, encoding="utf-8")

        if result.kept == 0:
            result.warnings.append("Nothing kept by 'keep' rules, check config.yml")

        s.output_dir.mkdir(parents=True, exist_ok=True)
        output_file = s.output_dir / s.name_template.format(version=version)
        if output_file.exists():
            output_file.unlink()
        write_archive(pack_dir, output_file, s.archive_format)

        result.output_file = str(output_file)
        result.output_size_mb = output_file.stat().st_size / 1024 / 1024
        result.status = "ok"
    except Exception as e:
        result.status = "failed"
        result.error = f"{type(e).__name__}: {e}"
        log.error(f"[{version}] FAILED: {result.error}")
        log.debug(f"[{version}] traceback:", exc_info=True)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        result.duration_s = time.monotonic() - start

    for w in result.warnings:
        log.warning(f"[{version}] {w}")
    if result.status == "ok":
        log.info(f"[{version}] done in {result.duration_s:.1f}s: kept={result.kept}, "
                 f"shrunk={result.shrunk}, dropped={result.dropped}, "
                 f"output={result.output_size_mb:.2f} MB -> {result.output_file}")
    return result


def print_summary(results: list[VersionResult], log: logging.Logger) -> None:
    log.info("=" * 78)
    log.info("SUMMARY")
    log.info("=" * 78)
    header = f"{'version':<12}{'status':<9}{'kept':>8}{'shrunk':>9}{'pack_fmt':>10}{'out MB':>9}{'sec':>7}"
    log.info(header)
    log.info("-" * len(header))
    for r in results:
        fmt = str(r.pack_format) if r.pack_format is not None else "-"
        log.info(f"{r.version:<12}{r.status:<9}{r.kept:>8}{r.shrunk:>9}"
                 f"{fmt:>10}{r.output_size_mb:>9.2f}{r.duration_s:>7.1f}")
    ok = [r for r in results if r.status == "ok"]
    failed = [r for r in results if r.status == "failed"]
    warned = [r for r in results if r.warnings]
    log.info("-" * len(header))
    log.info(f"Total: {len(results)} | OK: {len(ok)} | Failed: {len(failed)} | With warnings: {len(warned)}")
    if failed:
        log.info("Failed versions:")
        for r in failed:
            log.info(f"  - {r.version}: {r.error}")
    if warned:
        log.info("Warnings:")
        for r in warned:
            for w in r.warnings:
                log.info(f"  - {r.version}: {w}")


def main() -> int:
    log = make_logger()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log.info(f"Started at {datetime.now().isoformat(timespec='seconds')}")

    try:
        s = load_settings()
    except Exception as e:
        log.error(f"Config error: {e}")
        return 2

    log_path = s.reports_dir / f"report_{stamp}.log"
    add_file_log(log, log_path)
    log.info(f"Log file: {log_path}")
    log.info(f"Versions: {', '.join(s.versions)} | archive: {s.name_template} | "
             f"keep rules: {len(s.keep)} | shrink rules: {len(s.shrink)}")

    session = requests.Session()
    session.headers["User-Agent"] = s.user_agent

    try:
        manifest = json.loads(http_get(session, s.manifest_url, s, log))
    except Exception as e:
        log.error(f"Could not load Mojang manifest: {e}")
        return 3

    results = [process_version(session, v, manifest, s, log) for v in s.versions]
    print_summary(results, log)
    log.info(f"Finished at {datetime.now().isoformat(timespec='seconds')}")
    return 1 if any(r.status == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())