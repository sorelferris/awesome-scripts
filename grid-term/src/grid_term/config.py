"""Read and atomically replace the user's private, named terminal profiles."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, replace
from pathlib import Path

MAX_WINDOWS = 16
NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")


@dataclass(frozen=True)
class Window:
    command: str = ""
    cwd: str = "~"


@dataclass(frozen=True)
class Config:
    windows: tuple[Window, ...] = (Window(),) * 4
    columns: int | None = None
    zoom: float | None = None

    def resolved(self) -> Config:
        windows = []
        for i, window in enumerate(self.windows, 1):
            cwd = check_text(os.path.abspath(os.path.expanduser(window.cwd)))
            if not os.path.isdir(cwd):
                raise ValueError(f"window {i} directory does not exist: {cwd}")
            windows.append(replace(window, cwd=cwd))
        return replace(self, windows=tuple(windows))


def _base(key: str, default: str) -> Path:
    value = Path(os.environ.get(key, ""))
    return value if value.is_absolute() else Path.home() / default


def config_path() -> Path:
    return _base("XDG_CONFIG_HOME", ".config") / "grid-term" / "config.json"


def state_dir() -> Path:
    return _base("XDG_STATE_HOME", ".local/state") / "grid-term"


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def write_json(path: Path, data: dict) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False)
    write_bytes(path, (text + "\n").encode("utf-8"))


def check_name(value: str) -> str:
    if not NAME.fullmatch(value):
        raise ValueError(
            "use 1–40 letters (A-Z, a-z), digits, underscores or hyphens for a profile"
        )
    return value


def check_text(value: str) -> str:
    if not isinstance(value, str) or re.search(
        r"[\x00-\x1f\x7f-\x9f\ud800-\udfff\u2028-\u202e\u2066-\u2069]", value
    ):
        raise ValueError("expected one line of text without control characters")
    return value


def check_zoom(value: float | None) -> float | None:
    if value is not None and (type(value) not in (int, float) or not (0.5 <= value <= 2.0)):
        raise ValueError("zoom must be auto or a number from 0.5 to 2.0")
    return value


def parse_profile(data: dict) -> Config:
    if not isinstance(data, dict) or set(data) - {"windows", "columns", "zoom"}:
        raise ValueError("expected a profile with windows and optional columns and zoom")
    items = data.get("windows")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_WINDOWS:
        raise ValueError(f"expected 1–{MAX_WINDOWS} windows")
    columns = data.get("columns")
    if columns is not None and (type(columns) is not int or not 1 <= columns <= len(items)):
        raise ValueError(f"columns must be null or an integer from 1 to {len(items)}")
    windows = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict) or set(item) - {"command", "cwd"}:
            raise ValueError(f"window {i} must be an object with optional command and cwd")
        cmd = check_text(item.get("command", ""))
        cwd = check_text(item.get("cwd", "~"))
        if not os.path.isabs(os.path.expanduser(cwd)):
            raise ValueError(f"window {i} needs an absolute path or a path starting with ~")
        windows.append(Window(cmd, cwd))
    return Config(tuple(windows), columns, check_zoom(data.get("zoom")))


def load_profiles() -> dict[str, Config]:
    path = config_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"default": Config()}
    try:
        data = json.loads(raw)
        if (
            not isinstance(data, dict)
            or set(data) != {"profiles"}
            or not isinstance(data["profiles"], dict)
        ):
            raise ValueError('expected a top-level "profiles" object')
        profiles = {"default": Config()}
        for name, profile in data["profiles"].items():
            profiles[check_name(name)] = parse_profile(profile)
        return profiles
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def save_profiles(profiles: dict[str, Config]) -> None:
    write_json(config_path(), {"profiles": {k: asdict(v) for k, v in profiles.items()}})
