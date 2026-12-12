"""One report file per run. The console is driven by the UI, so only the file gets log records."""
import logging
from datetime import datetime
from pathlib import Path


def setup(reports_dir: Path) -> tuple[logging.Logger, str]:
    logger = logging.getLogger("mctc")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    logger.propagate = False
    try:
        reports_dir.mkdir(parents=True, exist_ok=True)
        path = reports_dir / f"report_{datetime.now():%Y%m%d_%H%M%S}.log"
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
        return logger, str(path)
    except OSError as exc:
        logger.addHandler(logging.NullHandler())
        return logger, f"unavailable ({exc})"