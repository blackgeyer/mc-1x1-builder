"""Archive writers: zip (AES via pyzipper when a password is set), tar.gz, and rar (external rar tool)."""
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

from .errors import AppError

EXTENSIONS = {"zip": ".zip", "rar": ".rar", "tar.gz": ".tar.gz"}


def extension(fmt: str) -> str:
    if fmt not in EXTENSIONS:
        raise AppError("error.bad_format", fmt=fmt)
    return EXTENSIONS[fmt]


def _files(src: Path, exclude: tuple[str, ...]) -> list[Path]:
    result = []
    for path in src.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(src)
        if exclude and rel.parts and rel.parts[0] in exclude:
            continue
        result.append(path)
    return sorted(result)


def create(src: Path, out: Path, fmt: str, password: str | None = None,
           exclude: tuple[str, ...] = ()) -> None:
    extension(fmt)
    files = _files(src, exclude)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            out.unlink()
        if fmt == "zip":
            _zip(src, files, out, password)
        elif fmt == "tar.gz":
            if password:
                raise AppError("error.tar_password")
            _targz(src, files, out)
        else:
            _rar(src, files, out, password)
    except OSError as exc:
        raise AppError("error.io", path=str(out), reason=str(exc)) from exc


def _zip(src: Path, files: list[Path], out: Path, password: str | None) -> None:
    if password:
        try:
            import pyzipper
        except ImportError as exc:
            raise AppError("error.pyzipper_missing") from exc
        with pyzipper.AESZipFile(out, "w", compression=zipfile.ZIP_DEFLATED,
                                 encryption=pyzipper.WZ_AES) as zf:
            zf.setpassword(password.encode("utf-8"))
            for path in files:
                zf.write(path, path.relative_to(src).as_posix())
        return
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, path.relative_to(src).as_posix())


def _targz(src: Path, files: list[Path], out: Path) -> None:
    with tarfile.open(out, "w:gz") as tar:
        for path in files:
            tar.add(path, arcname=path.relative_to(src).as_posix(), recursive=False)


def _rar(src: Path, files: list[Path], out: Path, password: str | None) -> None:
    exe = next((shutil.which(c) for c in ("rar", "rar.exe") if shutil.which(c)), None)
    if exe is None:
        raise AppError("error.rar_missing")
    # File list goes through a list file so long projects do not hit the command-line length limit.
    with tempfile.NamedTemporaryFile("w", suffix=".lst", delete=False, encoding="utf-8") as fh:
        fh.write("\n".join(p.relative_to(src).as_posix() for p in files))
        list_path = fh.name
    try:
        cmd = [exe, "a", "-idq"]
        if password:
            cmd.append(f"-p{password}")
        cmd += [str(out), f"@{list_path}"]
        result = subprocess.run(cmd, cwd=str(src), capture_output=True, text=True)
        if result.returncode != 0:
            raise AppError("error.rar_failed", code=result.returncode)
    finally:
        Path(list_path).unlink(missing_ok=True)
