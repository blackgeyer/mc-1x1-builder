"""Filesystem helpers that turn OS errors into AppError with a locale key."""
import shutil
from pathlib import Path

from .errors import AppError


def make_dir(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise AppError("error.io", path=str(path), reason=str(exc)) from exc


def write_bytes(path: Path, data: bytes) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError as exc:
        raise AppError("error.io", path=str(path), reason=str(exc)) from exc


def read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise AppError("error.io", path=str(path), reason=str(exc)) from exc


def remove_tree(path: Path) -> None:
    try:
        shutil.rmtree(path)
    except OSError as exc:
        raise AppError("error.io", path=str(path), reason=str(exc)) from exc
