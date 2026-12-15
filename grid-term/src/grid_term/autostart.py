"""Manage a single user login item without launching anything in this session."""

from __future__ import annotations

import os
import plistlib
import re
import sys
from pathlib import Path
from xml.parsers.expat import ExpatError

from .config import NAME, check_name, write_bytes

_LABEL = "org.pypi.grid-term"


def _path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{_LABEL}.plist"
    if sys.platform.startswith("linux"):
        root = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        if not root.is_absolute():
            root = Path.home() / ".config"
        return root / "autostart" / "grid-term.desktop"
    raise RuntimeError("Login startup is supported on Linux and macOS only.")


def _entry(profile: str) -> bytes:
    try:
        check_name(profile)
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc
    # Resolving symlinks would bypass a virtual environment's interpreter.
    python = os.path.abspath(sys.executable)
    if not sys.executable or not python.isprintable():
        raise RuntimeError("Invalid Python interpreter path for login startup.")
    # Run from / so -m won't import a same-named file from the user's home.
    args = ["-m", "grid_term", f"--profile={profile}"]
    if sys.platform == "darwin":
        job = {
            "Label": _LABEL,
            "ProgramArguments": [python, *args],
            "WorkingDirectory": "/",
            "LimitLoadToSessionType": "Aqua",
            "RunAtLoad": True,
        }
        env = {
            key: os.environ[key]
            for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME")
            if os.path.isabs(os.environ.get(key, ""))
        }
        if env:
            job["EnvironmentVariables"] = env
        return plistlib.dumps(job)

    if "=" in python:
        raise RuntimeError("Desktop entry executable paths cannot contain '='.")
    # Desktop entries unescape strings first, then parse the quoted Exec line.
    quoted = re.sub(r'(["$\\`])', r"\\\1", python)
    quoted = quoted.replace("\\", "\\\\").replace("%", "%%")
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=grid-term\n"
        "Path=/\n"
        "Terminal=false\n"
        f'Exec="{quoted}" {" ".join(args)}\n'
        "X-GridTerm-Managed=true\n"
    ).encode()


def _installed(path: Path) -> str | None:
    error = RuntimeError(f"Unrecognized login item. Leaving it untouched: {path}")
    if path.is_symlink():
        raise error
    if not path.exists():
        return None
    if not path.is_file():
        raise error
    data = path.read_bytes()
    if sys.platform == "darwin":
        try:
            job = plistlib.loads(data)
        except (plistlib.InvalidFileException, ExpatError, ValueError):
            raise error from None
        if not isinstance(job, dict) or job.get("Label") != _LABEL or not job.get("RunAtLoad"):
            raise error
        args = job.get("ProgramArguments")
        if not isinstance(args, list) or len(args) != 4 or args[1:3] != ["-m", "grid_term"]:
            raise error
        match = re.fullmatch(rf"--profile=({NAME.pattern})", str(args[3]))
    else:
        if b"X-GridTerm-Managed=true" not in data.splitlines():
            raise error
        match = re.search(
            rf'^Exec=".*" -m grid_term --profile=({NAME.pattern})$',
            data.decode(errors="replace"),
            re.MULTILINE,
        )
    if not match:
        raise error
    return match[1]


def manage(action: str, profile: str) -> str:
    """Report or change the registered profile for the next graphical login."""
    path = _path()
    active = _installed(path)
    if action == "on":
        write_bytes(path, _entry(profile))
        active = profile
    elif action == "off":
        if active:
            path.unlink()
        active = None
    elif action != "status":
        raise RuntimeError(f"Unknown login startup action: {action}")
    state = f"on (profile {active})" if active else "off"
    return f"Login startup: {state} [{path}]"
