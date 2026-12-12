"""Mojang manifest, client.jar download (SHA-1 checked, cached) and pack.mcmeta lookup inside the jar."""
import hashlib
import json
import time
import zipfile
from pathlib import Path
from typing import Any

import requests

from .errors import AppError
from .fsutil import make_dir
from .paths import resolve


def http_get(session: requests.Session, url: str, settings: dict, log) -> bytes:
    net = settings["network"]
    retries = max(1, int(net["retries"]))
    timeout = float(net["timeout_s"])
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=timeout)
            response.raise_for_status()
            return response.content
        except requests.RequestException as exc:
            last_error = exc
            log.warning(f"GET {url} failed ({attempt}/{retries}): {exc}")
            time.sleep(2 * attempt)
    raise AppError("error.network", url=url, reason=str(last_error))


def load_manifest(session, settings: dict, log) -> dict:
    url = settings["mojang_manifest_url"]
    raw = http_get(session, url, settings, log)
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise AppError("error.network", url=url, reason=str(exc)) from exc
    if not isinstance(data, dict) or not isinstance(data.get("versions"), list):
        raise AppError("error.network", url=url, reason="unexpected manifest format")
    return data


def release_ids(manifest: dict) -> list[str]:
    return [e["id"] for e in manifest.get("versions", []) if e.get("type") == "release" and "id" in e]


def _sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def client_jar(session, version: str, manifest: dict, settings: dict, log) -> Path:
    entry = next((e for e in manifest.get("versions", []) if e.get("id") == version), None)
    if entry is None:
        raise AppError("error.version_not_found", version=version)
    try:
        client = json.loads(http_get(session, entry["url"], settings, log))["downloads"]["client"]
        expected, url = client["sha1"], client["url"]
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("error.manifest_bad", version=version) from exc

    cache = resolve(settings["cache_dir"])
    make_dir(cache)
    jar = cache / f"{version}_client.jar"
    try:
        if jar.is_file() and _sha1(jar) == expected:
            log.info(f"[{version}] client.jar cached (SHA-1 OK)")
            return jar
        if jar.exists():
            jar.unlink()
        log.info(f"[{version}] downloading client.jar")
        jar.write_bytes(http_get(session, url, settings, log))
        ok = _sha1(jar) == expected
    except OSError as exc:
        raise AppError("error.io", path=str(jar), reason=str(exc)) from exc
    if not ok:
        jar.unlink(missing_ok=True)
        raise AppError("error.sha1", version=version)
    log.info(f"[{version}] download verified (SHA-1 OK)")
    return jar


def pack_format_from_jar(jar: Path) -> Any:
    """Return pack_format from pack.mcmeta inside the jar, or None if it is missing."""
    try:
        with zipfile.ZipFile(jar) as zf:
            if "pack.mcmeta" not in zf.namelist():
                return None
            meta = json.loads(zf.read("pack.mcmeta").decode("utf-8-sig"))
    except (OSError, zipfile.BadZipFile, ValueError):
        return None
    pack = meta.get("pack") if isinstance(meta, dict) else None
    return pack.get("pack_format") if isinstance(pack, dict) else None
