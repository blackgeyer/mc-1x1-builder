"""start.sh -s: prints the plan, builds it without prompts, prints a table and writes a JSON report."""
from core import archiver, autobuild
from core.errors import AppError

EXIT_OK, EXIT_FAILED, EXIT_CONFIG = 0, 1, 2


def build_overrides(args) -> dict:
    versions = None
    if args.versions:
        versions = [v.strip() for v in args.versions.split(",") if v.strip()] or None
    compress = None
    if args.size is not None:
        compress = True
    if args.no_compress:
        compress = False
    return {
        "projects": args.project or None,
        "versions": versions,
        "compress": compress,
        "size": args.size,
        "method": args.method,
        "archive_format": args.archive,
        "password_env": args.password_env,
        "on_license_conflict": args.on_license_conflict,
        "replace_from": args.replace_from,
        "archive_project": True if args.archive_project else None,
    }


def _describe(app, job: autobuild.Job) -> str:
    if job.error:
        return f"{job.project}: {app.tr(job.error.key, **job.error.params)}"
    d = job.data
    fmt = d.get("archive_format", app.settings["defaults"]["archive_format"])
    if d["material"]["type"] == "default":
        source = f"default {d['material']['version']}"
    else:
        source = f"custom {d['material'].get('path', '')}"
    compress = f"{d['size']}x{d['size']} {d['method']}" if d.get("compress") else "off"
    return (f"{job.title}: source={source}, compress={compress}, "
            f"output={job.label}{archiver.extension(fmt)}")


def _print_table(app, outcomes: list[autobuild.Outcome]) -> None:
    tr, con = app.tr, app.con
    header = f"{'job':<30}{'status':<9}{'pack_fmt':>9}  {'source':<12}detail"
    con.line(header)
    con.line("-" * 78)
    for o in outcomes:
        r = o.result or {}
        fmt = "-" if r.get("pack_format") is None else str(r["pack_format"])
        if o.error:
            detail = tr(o.error.key, **o.error.params)
        else:
            detail = r.get("output", "")
        con.line(f"{o.job.title[:29]:<30}{o.status:<9}{fmt:>9}  "
                 f"{str(r.get('source', '-')):<12}{detail}")


def run(app, args) -> int:
    tr = app.tr
    for note in app.notes:
        app.con.line(f"note: {note}")

    try:
        cfg, notes = autobuild.load_config(build_overrides(args))
        for note in notes:
            app.con.line(f"note: {note}")
        jobs = autobuild.plan(app.settings, cfg)
    except AppError as exc:
        app.con.line(tr("auto.config_error", reason=tr(exc.key, **exc.params)))
        return EXIT_CONFIG

    if not jobs:
        app.con.line(tr("auto.nothing"))
        return EXIT_FAILED

    if args.dry_run:
        app.con.line(tr("auto.plan_title"))
        for job in jobs:
            app.con.line("  " + _describe(app, job))
        return EXIT_OK

    def emit(key: str, **params) -> None:
        app.con.line(tr(key, **params))

    try:
        outcomes = autobuild.execute(app.settings, jobs, cfg, app.session, app.log, emit)
    except AppError as exc:
        app.con.line(tr("auto.config_error", reason=tr(exc.key, **exc.params)))
        return EXIT_CONFIG

    app.con.line("")
    _print_table(app, outcomes)
    app.con.line("")

    path = autobuild.write_report(app.settings, outcomes, cfg)
    app.con.line(tr("auto.report", path=path) if path else tr("auto.report_failed"))

    ok = sum(1 for o in outcomes if o.status == "ok")
    skipped = sum(1 for o in outcomes if o.status == "skipped")
    failed = sum(1 for o in outcomes if o.status == "failed")
    app.con.line(tr("auto.summary", ok=ok, skipped=skipped, failed=failed))
    return EXIT_FAILED if failed else EXIT_OK
