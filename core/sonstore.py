"""Read and write JSON without crashing on missing or damaged files."""
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any


def load_json(path: Path, default: Any) -> tuple[Any, str | None]:
    """Return (data, note). A damaged file is copied aside and the default is used."""
    if not path.is_file():
        return default, None
    try:
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            return default, f"{path.name} is empty, defaults used"
        return json.loads(text), None
    except (OSError, ValueError) as exc:
        backup = path.with_name(f"{path.name}.broken-{int(time.time())}")
        try:
            shutil.copy2(path, backup)
            note = f"{path.name} is damaged ({exc}); copied to {backup.name}, defaults used"
        except OSError:
            note = f"{path.name} is damaged ({exc}); defaults used"
        return default, note


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
