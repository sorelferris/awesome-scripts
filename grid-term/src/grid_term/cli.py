"""Command line and interactive profile editor."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from . import __version__, autostart
from .config import (
    MAX_WINDOWS,
    Config,
    Window,
    check_name,
    check_text,
    check_zoom,
    config_path,
    load_profiles,
    parse_profile,
    save_profiles,
    state_dir,
)
from .layout import grid_columns


def describe(name: str, config: Config) -> None:
    count = len(config.windows)
    cols = grid_columns(count, config.columns)
    zoom = f"  GNOME zoom: {config.zoom or 'auto'}" if sys.platform != "darwin" else ""
    print(f"[{name}]  Windows: {count}  Columns: {cols}{zoom}")
    print("   #  (row,col)  Directory  →  Command")
    for i, win in enumerate(config.windows):
        print(
            f"  {i + 1:2}  ({i // cols + 1},{i % cols + 1})  {win.cwd}  →  {win.command or '[shell]'}"
        )


def ask(prompt, default, parse):
    while True:
        answer = input(f"{prompt} [{default}]: ")
        try:
            return parse(answer or str(default))
        except ValueError as exc:
            print(f"  {exc}", file=sys.stderr)


def number(value: str, maximum: int) -> int:
    if not value.isdecimal() or not 1 <= int(value) <= maximum:
        raise ValueError(f"Enter an integer from 1 to {maximum}.")
    return int(value)


def directory(value: str) -> str:
    path = os.path.expanduser(check_text(value))
    if not os.path.isdir(path) or (value.startswith("~") and not os.path.isabs(path)):
        raise ValueError("Enter an existing directory.")
    return value if value.startswith("~") else os.path.abspath(path)


def edit(name: str, old: Config) -> Config | None:
    print(f"Editing [{name}]. Enter keeps a value. Ctrl+C cancels without saving.")
    count = ask("Windows", len(old.windows), lambda v: number(v, MAX_WINDOWS))
    cols = ask(
        "Columns",
        old.columns if old.columns and old.columns <= count else "auto",
        lambda v: None if v == "auto" else number(v, count),
    )
    zoom = old.zoom
    if sys.platform.startswith("linux"):
        zoom = ask(
            "GNOME zoom (auto or 0.5–2.0)",
            zoom or "auto",
            lambda v: None if v == "auto" else check_zoom(float(v)),
        )
    print("Leave the command blank for a shell. Use - to clear a saved command.")
    windows = []
    for i in range(count):
        win = old.windows[i] if i < len(old.windows) else Window()
        cmd = ask(f"  {i + 1}. Command", win.command, check_text)
        cwd = ask("     Directory", win.cwd, directory)
        windows.append(Window("" if cmd == "-" else cmd, cwd))

    result = Config(tuple(windows), cols, zoom)
    print()
    describe(name, result)
    print("Only new windows run commands. Close a window to reapply its startup settings.")
    if input("Save this profile? [Y/n] ").strip().lower() in ("", "y", "yes"):
        return result
    return None


@contextmanager
def locked(name: str):
    if os.name != "posix":
        yield
        return
    import fcntl

    state_dir().mkdir(parents=True, mode=0o700, exist_ok=True)
    with (state_dir() / f"{name}.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"Another grid-term operation is in progress ({name}).") from None
        yield


def launch(profile: str, config: Config) -> None:
    if sys.platform.startswith("linux"):
        if os.environ.get("XDG_SESSION_TYPE") == "wayland" or (
            os.environ.get("WAYLAND_DISPLAY") and os.environ.get("XDG_SESSION_TYPE") != "x11"
        ):
            raise RuntimeError(
                "Wayland cannot tile these windows. Log in to a GNOME X11 session."
            )
        if not os.environ.get("DISPLAY"):
            raise RuntimeError("No X11 display. Run from a GNOME X11 desktop or use --dry-run.")
        from .linux import launch as open_grid
    elif sys.platform == "darwin":
        from .macos import launch as open_grid
    else:
        raise RuntimeError("Supported desktops: GNOME on X11 and macOS Terminal.app.")

    with locked(f"launch-{profile.encode().hex()}"):
        open_grid(profile, config.resolved())


def run(args: argparse.Namespace) -> None:
    name = check_name(args.profile)
    if args.autostart in ("off", "status"):
        print(autostart.manage(args.autostart, name))
        return
    profiles = load_profiles()
    if args.config or args.import_file:
        if args.import_file:
            result = parse_profile(json.loads(args.import_file.read_text(encoding="utf-8")))
            describe(name, result)
            result.resolved()
            print("Review every command. A login profile will run automatically at next login.")
            action = "Replace" if name in profiles else "Create"
            if input(f"{action} profile [{name}]? [y/N] ").strip().lower() not in ("y", "yes"):
                result = None
        else:
            result = edit(name, profiles.get(name, Config()))
        if result is None:
            print("Cancelled. No changes saved.")
            return
        with locked("config"):
            current = load_profiles()
            if current.get(name) != profiles.get(name):
                raise RuntimeError(f"Profile {name!r} changed during editing. Please retry.")
            current[name] = result
            save_profiles(current)
        command = "grid-term" if name == "default" else f"grid-term --profile={name}"
        print(f"Saved {config_path()}\nRun: {command}")
        return
    if args.list:
        for key, cfg in profiles.items():
            print(f"{key}  ({len(cfg.windows)} windows)")
        return
    if name not in profiles:
        raise ValueError(f"Unknown profile. Create it with grid-term --config --profile={name}")
    config = profiles[name]
    if args.dry_run:
        describe(name, config)
    elif args.export:
        print(json.dumps(asdict(config), indent=2, ensure_ascii=False))
    elif args.autostart:
        config.resolved()
        print(autostart.manage(args.autostart, name))
    else:
        launch(name, config)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="grid-term",
        description="Open a saved grid of terminal windows.",
        allow_abbrev=False,
    )
    parser.add_argument("-p", "--profile", default="default", help="select a named profile")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("-c", "--config", action="store_true", help="create or edit a profile")
    actions.add_argument("-n", "--dry-run", action="store_true", help="preview without launching")
    actions.add_argument(
        "--export", action="store_true", help="write this profile as JSON to stdout"
    )
    actions.add_argument(
        "--import",
        dest="import_file",
        type=Path,
        metavar="FILE",
        help="review and save a JSON profile without running it",
    )
    actions.add_argument("--list", action="store_true", help="list saved profiles")
    actions.add_argument(
        "--autostart", choices=("on", "off", "status"), help="manage login startup"
    )
    actions.add_argument("-V", "--version", action="store_true", help="show version")
    args = parser.parse_args(argv)
    try:
        if args.version:
            print("grid-term", __version__)
        else:
            run(args)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"grid-term: {exc}", file=sys.stderr)
        return 1
    return 0
