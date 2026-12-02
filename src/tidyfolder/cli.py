"""Headless CLI built on the same core the GUI uses."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tidyfolder import __version__
from tidyfolder.constants import APP_NAME
from tidyfolder.core.categories import default_rules
from tidyfolder.core.executor import execute
from tidyfolder.core.journal import JournalWriter, iter_summaries
from tidyfolder.core.models import ConflictPolicy, DateSource, OrganizeMode
from tidyfolder.core.paths import ensure_data_dirs, journal_dir, resolve_data_dir, settings_path
from tidyfolder.core.planner import build_plan
from tidyfolder.core.safety import SafetyLevel, check_folder
from tidyfolder.core.scanner import ScanOptions, scan
from tidyfolder.core.settings import Settings, export_rules, import_rules, load_settings, save_settings
from tidyfolder.core.undo import undo_run

EXIT_OK = 0
EXIT_PARTIAL = 1
EXIT_USAGE = 2
EXIT_UNEXPECTED = 3


def human_size(value: int) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tidyfolder", description=f"{APP_NAME} - sort files into folders, safely.")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = parser.add_subparsers(dest="command")

    organize = sub.add_parser("organize", help="Scan a folder and organize its files.")
    organize.add_argument("path", type=Path)
    organize.add_argument("--mode", choices=[mode.value for mode in OrganizeMode], default=None)
    organize.add_argument("--recursive", action="store_true", help="Include subfolders.")
    organize.add_argument("--max-depth", type=int, default=None)
    organize.add_argument("--conflict", choices=[policy.value for policy in ConflictPolicy], default=None)
    organize.add_argument("--date-source", choices=[source.value for source in DateSource], default=None)
    organize.add_argument("--dry-run", action="store_true", help="Print the plan and change nothing.")
    organize.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")
    organize.add_argument("--json", action="store_true", help="Machine readable output.")

    undo = sub.add_parser("undo", help="Undo a previous run.")
    undo.add_argument("run_id", nargs="?", default=None)
    undo.add_argument("--last", action="store_true", help="Undo the newest run.")
    undo.add_argument("--json", action="store_true")

    history = sub.add_parser("history", help="List recent runs.")
    history.add_argument("--limit", type=int, default=20)
    history.add_argument("--json", action="store_true")

    rules = sub.add_parser("rules", help="Import, export or reset rules.")
    group = rules.add_mutually_exclusive_group(required=True)
    group.add_argument("--export", metavar="FILE", type=Path)
    group.add_argument("--import", dest="import_file", metavar="FILE", type=Path)
    group.add_argument("--reset", action="store_true")

    gui = sub.add_parser("gui", help="Open the graphical window.")
    gui.add_argument("--minimized", action="store_true")

    return parser


def _context() -> tuple[Path, Settings]:
    data_dir = resolve_data_dir()
    ensure_data_dirs(data_dir)
    settings = load_settings(settings_path(data_dir))
    return data_dir, settings


def _apply_overrides(settings: Settings, args: argparse.Namespace) -> Settings:
    if args.mode is not None:
        settings.mode = OrganizeMode(args.mode)
    if args.conflict is not None:
        settings.conflict_policy = ConflictPolicy(args.conflict)
    if args.date_source is not None:
        settings.date_source = DateSource(args.date_source)
    if args.recursive:
        settings.include_subfolders = True
    if args.max_depth is not None:
        settings.max_depth = max(1, args.max_depth)
    return settings


def command_organize(args: argparse.Namespace) -> int:
    data_dir, settings = _context()
    settings = _apply_overrides(settings, args)
    root = args.path.expanduser()
    if not root.exists() or not root.is_dir():
        print(f"Cannot organize {root}: it is not a folder.", file=sys.stderr)
        return EXIT_USAGE
    report = check_folder(root, data_dir=data_dir)
    if report.level is SafetyLevel.BLOCK:
        for reason in report.reasons:
            print(reason, file=sys.stderr)
        return EXIT_USAGE
    if report.level is SafetyLevel.WARN:
        for warning in report.warnings:
            print(f"Warning: {warning}", file=sys.stderr)
        if not args.dry_run and not args.yes:
            print("Pass --yes to confirm you understand these warnings.", file=sys.stderr)
            return EXIT_USAGE

    skipped: list[Any] = []
    scan_opts = ScanOptions(
        include_subfolders=settings.include_subfolders,
        max_depth=settings.max_depth,
        skip_hidden=settings.skip_hidden,
        skip_shortcuts=settings.skip_shortcuts,
        ignore_patterns=tuple(settings.ignore_patterns),
        exclude_dirs=frozenset(rule.dest.split("/")[0].casefold() for rule in settings.rules if rule.dest),
    )
    entries = list(scan(root, scan_opts, skipped=skipped))
    plan = build_plan(entries, root, settings.plan_options(), skipped=skipped)
    stats = plan.stats()
    if args.dry_run:
        return _print_dry_run(plan, stats, json_output=args.json)
    if not args.yes:
        answer = input(f"Move {stats.files} file(s) in {root}? [y/N] ").strip().casefold()
        if answer not in {"y", "yes"}:
            print("Nothing was moved.")
            return EXIT_OK
    journal = JournalWriter(journal_dir(data_dir), source="cli")
    result = execute(plan, journal)
    if args.json:
        payload = {
            "run_id": result.run_id,
            "root": str(root),
            "moved": result.moved,
            "skipped": result.skipped,
            "failed": result.failed,
            "cancelled": result.cancelled,
            "duration_s": round(result.duration_s, 3),
            "failures": [{"path": str(f.path), "message": f.message} for f in result.failures],
        }
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"Organized {result.moved} file(s); skipped {result.skipped}, failed {result.failed}.")
        for failure in result.failures:
            print(f"  {failure.path}: {failure.message}", file=sys.stderr)
        print(f"Run id: {result.run_id} (undo with: tidyfolder undo {result.run_id})")
    return EXIT_PARTIAL if result.failed else EXIT_OK


def _print_dry_run(plan: Any, stats: Any, *, json_output: bool) -> int:
    planned = plan.active_items
    if json_output:
        payload = {
            "dry_run": True,
            "root": str(plan.root),
            "mode": plan.mode.value,
            "planned": stats.files,
            "skipped": len(plan.skipped),
            "bytes": stats.total_bytes,
            "categories": [{"name": name, "count": count, "bytes": size} for name, count, size in stats.categories],
            "items": [{"src": str(item.src), "dst": str(item.dest), "category": item.category} for item in planned],
        }
        print(json.dumps(payload, ensure_ascii=False))
        return EXIT_OK
    if not planned:
        print("Nothing to organize: this folder is already tidy.")
        return EXIT_OK
    print(f"Plan for {plan.root} ({plan.mode.value}): {stats.files} file(s), {human_size(stats.total_bytes)}")
    for item in planned:
        print(f"  {item.src.name}  ->  {item.dest.relative_to(plan.root)}  [{item.category}]")
    if plan.skipped:
        print(f"Skipped {len(plan.skipped)} item(s):")
        for skipped_item in plan.skipped[:20]:
            print(f"  {skipped_item.name}: {skipped_item.reason}")
    return EXIT_OK


def command_undo(args: argparse.Namespace) -> int:
    data_dir, _settings = _context()
    folder = journal_dir(data_dir)
    target: Path | None = None
    if args.run_id:
        candidate = folder / args.run_id
        if not candidate.suffix:
            candidate = candidate.with_suffix(".jsonl")
        if candidate.is_file():
            target = candidate
        else:
            target = next((summary.path for summary in iter_summaries(folder) if summary.run_id == args.run_id), None)
    else:
        target = next((summary.path for summary in iter_summaries(folder) if not summary.undone and summary.moved > 0), None)
    if target is None:
        print("No run to undo.", file=sys.stderr)
        return EXIT_USAGE
    result = undo_run(target)
    if args.json:
        print(
            json.dumps(
                {
                    "run_id": result.run_id,
                    "restored": result.restored,
                    "skipped": result.skipped,
                    "failed": result.failed,
                    "conflicts": result.conflicts,
                    "already_undone": result.already_undone,
                },
                ensure_ascii=False,
            )
        )
    elif result.already_undone:
        print("This run was already undone.")
    else:
        print(f"Restored {result.restored} file(s); {result.skipped} skipped, {result.failed} failed.")
        for failure in result.failures:
            print(f"  {failure.path}: {failure.message}", file=sys.stderr)
    return EXIT_PARTIAL if result.failed else EXIT_OK


def command_history(args: argparse.Namespace) -> int:
    data_dir, _settings = _context()
    summaries = iter_summaries(journal_dir(data_dir))[: max(1, args.limit)]
    if args.json:
        payload = [
            {
                "run_id": summary.run_id,
                "root": str(summary.root),
                "mode": summary.mode,
                "source": summary.source,
                "started_at": summary.started_at.isoformat() if summary.started_at else None,
                "status": summary.status_label,
                "moved": summary.moved,
                "failed": summary.failed,
            }
            for summary in summaries
        ]
        print(json.dumps(payload, ensure_ascii=False))
        return EXIT_OK
    if not summaries:
        print("No runs yet.")
        return EXIT_OK
    header = f"{'Started':<20} {'Status':<12} {'Moved':>6} {'Failed':>6}  Folder"
    print(header)
    for summary in summaries:
        started = summary.started_at.strftime("%Y-%m-%d %H:%M") if summary.started_at else "?"
        print(f"{started:<20} {summary.status_label:<12} {summary.moved:>6} {summary.failed:>6}  {summary.root}")
    return EXIT_OK


def command_rules(args: argparse.Namespace) -> int:
    data_dir, settings = _context()
    path = settings_path(data_dir)
    if args.export:
        args.export.write_text(export_rules(settings.rules), encoding="utf-8")
        print(f"Exported {len(settings.rules)} rule(s) to {args.export}")
        return EXIT_OK
    if args.import_file:
        try:
            settings.rules = import_rules(args.import_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"Cannot import rules: {exc}", file=sys.stderr)
            return EXIT_USAGE
        save_settings(path, settings)
        print(f"Imported {len(settings.rules)} rule(s).")
        return EXIT_OK
    settings.rules = default_rules()
    save_settings(path, settings)
    print("Rules reset to the defaults.")
    return EXIT_OK


def command_gui(args: argparse.Namespace) -> int:
    from tidyfolder.app import main as gui_main

    return gui_main(["--minimized"] if args.minimized else [])


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        return command_gui(argparse.Namespace(minimized=False))
    handlers = {
        "organize": command_organize,
        "undo": command_undo,
        "history": command_history,
        "rules": command_rules,
        "gui": command_gui,
    }
    try:
        return handlers[args.command](args)
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - last resort for a friendly CLI
        print(f"Unexpected error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_UNEXPECTED


if __name__ == "__main__":
    raise SystemExit(main())
