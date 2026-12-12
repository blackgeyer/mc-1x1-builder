
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from . import license_check, projects, validation
from .errors import AppError
from .jsonstore import load_json, save_json
from .paths import CONFIG_DIR, resolve
from .textures import RESIZE_METHODS, SourceReader

AUTO_FILE = CONFIG_DIR / "auto.json"
ARCHIVE_FORMATS = ("zip", "rar", "tar.gz")
LICENSE_POLICIES = ("skip", "pass")

DEFAULT_AUTO: dict[str, Any] = {
    "projects": [],               # empty: auto_projects from settings, else all projects
    "versions": [],               # empty: use each project's own material
    "compress": None,             # None: use project value
    "size": None,
    "method": None,
    "exceptions": [],             # added to each project's exceptions
    "archive_format": None,
    "password_env": None,         # name of the environment variable holding the password
    "on_license_conflict": "skip",
    "replace_from": None,         # absolute path to an archive with replacement textures
    "archive_project": False,
    "output_name": "{project}_{version}",
}

Emit = Callable[..., None]


@dataclass
class Job:
    project: str
    version: str | None
    data: dict
    label: str
    notes: list[str] = field(default_factory=list)
    error: AppError | None = None

    @property
    def title(self) -> str:
        return f"{self.project} @ {self.version}" if self.version else self.project


@dataclass
class Outcome:
    job: Job
    status: str                  # ok | skipped | failed
    error: AppError | None = None
    result: dict[str, Any] | None = None


def load_config(overrides: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    data, note = load_json(AUTO_FILE, {})
    notes = [note] if note else []
    cfg = dict(DEFAULT_AUTO)
    if isinstance(data, dict):
        cfg.update({k: v for k, v in data.items() if k in DEFAULT_AUTO})
    elif data:
        notes.append("auto.json has an unexpected structure, defaults used")
    cfg.update({k: v for k, v in overrides.items() if v is not None})
    validate(cfg)
    return cfg, notes


def validate(cfg: dict[str, Any]) -> None:
    def bad(key: str) -> AppError:
        return AppError("auto.bad_value", key=key)

    if cfg["on_license_conflict"] not in LICENSE_POLICIES:
        raise bad("on_license_conflict")
    size = cfg["size"]
    if size is not None and (isinstance(size, bool) or not isinstance(size, int)
                             or not 1 <= size <= 256):
        raise bad("size")
    if cfg["method"] is not None and cfg["method"] not in RESIZE_METHODS:
        raise bad("method")
    if cfg["archive_format"] is not None and cfg["archive_format"] not in ARCHIVE_FORMATS:
        raise bad("archive_format")
    for key in ("projects", "versions", "exceptions"):
        if not isinstance(cfg[key], list):
            raise bad(key)
    if any(not validation.VERSION_RE.match(str(v)) for v in cfg["versions"]):
        raise bad("versions")
    if any(validation.relative_path_error(str(p)) for p in cfg["exceptions"]):
        raise bad("exceptions")
    if cfg["replace_from"] is not None and not Path(str(cfg["replace_from"])).is_absolute():
        raise bad("replace_from")
    try:
        sample = str(cfg["output_name"]).format(project="x", version="x")
    except (KeyError, IndexError, ValueError) as exc:
        raise bad("output_name") from exc
    if not sample or "/" in sample or "\\" in sample:
        raise bad("output_name")


def plan(settings: dict, cfg: dict[str, Any]) -> list[Job]:
    names = list(cfg["projects"] or settings.get("auto_projects") or [])
    if not names:
        names = [name for name, _ in projects.list_projects(settings)]

    jobs: list[Job] = []
    for name in names:
        name_error = validation.name_error(name)
        if name_error:
            jobs.append(Job(name, None, {}, name, error=AppError(name_error)))
            continue
        try:
            base = projects.load_project(settings, name)
        except AppError as exc:
            jobs.append(Job(name, None, {}, name, error=exc))
            continue

        is_default = base["material"]["type"] == "default"
        if cfg["versions"] and not is_default:
            jobs.append(_job(settings, cfg, name, base, None,
                             ["versions ignored: material is custom"]))
        elif cfg["versions"]:
            for version in cfg["versions"]:
                jobs.append(_job(settings, cfg, name, base, version, []))
        else:
            jobs.append(_job(settings, cfg, name, base, None, []))
    return jobs


def _job(settings: dict, cfg: dict[str, Any], name: str, base: dict,
         version: str | None, notes: list[str]) -> Job:
    data = dict(base)
    if version is not None:
        data["material"] = {"type": "default", "version": version}
    if data["material"]["type"] == "default":
        data["pack_format"] = None  # always resolved automatically for Default materials
    if cfg["compress"] is not None:
        data["compress"] = bool(cfg["compress"])
    if cfg["size"] is not None:
        data["size"] = int(cfg["size"])
    if cfg["method"] is not None:
        data["method"] = cfg["method"]
    if cfg["archive_format"] is not None:
        data["archive_format"] = cfg["archive_format"]
    if cfg["exceptions"]:
        extra = [str(p).replace("\\", "/") for p in cfg["exceptions"]]
        data["exceptions"] = list(base.get("exceptions") or []) + extra
    label = str(cfg["output_name"]).format(project=name, version=version or "custom")
    return Job(name, version, data, label, list(notes))


def execute(settings: dict, jobs: list[Job], cfg: dict[str, Any], session, log,
            emit: Emit) -> list[Outcome]:
    password = None
    if cfg["password_env"]:
        password = os.environ.get(cfg["password_env"])
        if not password:
            raise AppError("auto.password_missing", env=cfg["password_env"])

    outcomes: list[Outcome] = []
    replaced: set[str] = set()
    for job in jobs:
        if job.error:
            log.error(f"[{job.project}] cannot plan: {job.error.key}")
            outcomes.append(Outcome(job, "failed", error=job.error))
            continue
        emit("auto.start", title=job.title)
        try:
            outcomes.append(_run_job(settings, job, cfg, session, log, password, replaced, emit))
        except AppError as exc:
            log.error(f"[{job.title}] {exc.key} {exc.params}")
            outcomes.append(Outcome(job, "failed", error=exc))
        except Exception as exc:
            log.exception(f"[{job.title}] unexpected error")
            outcomes.append(Outcome(job, "failed",
                                    error=AppError("error.unexpected", reason=str(exc))))

    if cfg["archive_project"]:
        _archive_projects(settings, jobs, cfg, password, log, emit)
    return outcomes


def _license_problem(reader: SourceReader, data: dict) -> str | None:
    """Return a locale key describing the conflict, or None if the licenses are compatible."""
    found, detected = projects.material_license(reader)
    if not found:
        return "license.missing_text"
    reason = license_check.check(detected, data["license"])
    return f"license.reason.{reason}" if reason else None


def _run_job(settings: dict, job: Job, cfg: dict[str, Any], session, log,
             password: str | None, replaced: set[str], emit: Emit) -> Outcome:
    data, name = job.data, job.project
    fmt = data.get("archive_format", settings["defaults"]["archive_format"])

    with projects.open_material(settings, data, session, log) as reader:
        if data["material"]["type"] == "custom":
            problem = _license_problem(reader, data)
            if problem:
                if cfg["on_license_conflict"] == "skip":
                    log.warning(f"[{job.title}] skipped: {problem}")
                    return Outcome(job, "skipped", error=AppError(problem))
                job.notes.append(f"license conflict ignored: {problem}")
                emit("auto.license_pass", title=job.title)

        if cfg["replace_from"] and name not in replaced:
            replaced.add(name)
            with SourceReader(Path(cfg["replace_from"])) as source:
                matched, skipped = projects.replace_textures(
                    settings, name, source, set(reader.names()))
            emit("auto.replaced", title=job.title, matched=matched, skipped=skipped)

        result = projects.build_extract(settings, name, data, reader, fmt, password, log,
                                        output_stem=job.label)

    if result["source"] == "fallback":
        job.notes.append("pack_format not found in jar or table, written as 0")
    result["warnings"] = list(result["warnings"]) + job.notes
    return Outcome(job, "ok", result=result)


def _archive_projects(settings: dict, jobs: list[Job], cfg: dict[str, Any],
                      password: str | None, log, emit: Emit) -> None:
    for name in dict.fromkeys(j.project for j in jobs if not j.error):
        try:
            data = projects.load_project(settings, name)
            fmt = (cfg["archive_format"] or data.get("archive_format")
                   or settings["defaults"]["archive_format"])
            path = projects.archive_project(settings, name, fmt, password)
            emit("auto.archived", path=str(path))
        except AppError as exc:
            log.error(f"archive {name} failed: {exc.key} {exc.params}")
            emit("auto.archive_failed", name=name)


def write_report(settings: dict, outcomes: list[Outcome], cfg: dict[str, Any]) -> str | None:
    rows = []
    for o in outcomes:
        r = o.result or {}
        rows.append({
            "project": o.job.project,
            "version": o.job.version,
            "label": o.job.label,
            "status": o.status,
            "error": o.error.key if o.error else None,
            "output": r.get("output"),
            "pack_format": r.get("pack_format"),
            "pack_format_source": r.get("source"),
            "kept": r.get("kept"),
            "shrunk": r.get("shrunk"),
            "dropped": r.get("dropped"),
            "warnings": r.get("warnings", []),
        })
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = resolve(settings["reports_dir"]) / f"auto_{stamp}.json"
    summary = {
        "finished": datetime.now().isoformat(timespec="seconds"),
        "config": cfg,          # never contains the password, only the variable name
        "results": rows,
    }
    try:
        save_json(path, summary)
    except OSError:
        return None
    return str(path)
