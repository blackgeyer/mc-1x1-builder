#!/usr/bin/env python3
"""mc-texturepack-creator: entry point.

  ./start.sh                 interactive menu
  ./start.sh -s [options]    automatic mode, no prompts
"""
import argparse

from core.errors import AppError
from ui import app_screens, auto_run
from ui.app import App


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="mc-texturepack-creator")
    p.add_argument("-s", "--auto", action="store_true",
                   help="build without prompts; the options below apply only with -s")
    p.add_argument("-p", "--project", action="append", metavar="NAME",
                   help="project to build (repeatable)")
    p.add_argument("-v", "--versions", metavar="LIST",
                   help="comma-separated Default versions, e.g. 1.20.1,1.21.4")
    p.add_argument("--size", type=int, metavar="N", help="compress to N x N (implies compress)")
    p.add_argument("--no-compress", action="store_true", help="do not compress textures")
    p.add_argument("--method", choices=["nearest", "bilinear", "bicubic", "box", "lanczos"])
    p.add_argument("--archive", choices=["zip", "rar", "tar.gz"], help="archive format")
    p.add_argument("--password-env", metavar="VAR",
                   help="environment variable that holds the archive password")
    p.add_argument("--license-policy", dest="on_license_conflict", choices=["skip", "pass"],
                   help="what to do when a Custom material license conflicts")
    p.add_argument("--replace-from", metavar="PATH",
                   help="absolute path to an archive with replacement textures")
    p.add_argument("--archive-project", action="store_true",
                   help="also archive each project into archives/")
    p.add_argument("--dry-run", action="store_true", help="print the plan and build nothing")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    try:
        app = App()
    except AppError as exc:
        print(f"Cannot start: {exc.key} {exc.params}")
        return 2

    try:
        if args.auto:
            return auto_run.run(app, args)
        if app.notes:
            app.con.window(app.tr("notice.title"), "\n".join(app.notes))
            app.con.wait()
        return app_screens.main_menu(app)
    except (KeyboardInterrupt, EOFError):
        print()
        return 130


if __name__ == "__main__":
    raise SystemExit(main())