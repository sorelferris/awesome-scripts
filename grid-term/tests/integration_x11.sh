#!/usr/bin/env bash
# Run after installing grid-term into an active venv on Ubuntu 24.04.
# Test dependencies: xvfb, xauth, mutter, dbus-daemon, gnome-terminal,
# python3-gi, gir1.2-wnck-3.0. No running desktop or root privileges needed.
set -euo pipefail
launcher=$(command -v grid-term)
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT

for size in 1920x1080 2560x1440 3840x2160; do
    home="$sandbox/$size"
    mkdir -m 700 -p "$home/run"
    env -i HOME="$home" PATH="$PATH" USER="$(id -un)" SHELL=/bin/bash \
        LANG=C.UTF-8 XDG_CONFIG_HOME="$home/.config" XDG_RUNTIME_DIR="$home/run" \
        XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_TYPE=x11 NO_AT_BRIDGE=1 \
        LIBGL_ALWAYS_SOFTWARE=1 MUTTER_PLUGIN="${MUTTER_PLUGIN:-}" \
        xvfb-run -a -s "-screen 0 ${size}x24 -dpi 96 -noreset" \
        dbus-run-session -- /usr/bin/python3 - "$launcher" "$size" <<'PY'
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, GLib, Wnck

launcher, size = sys.argv[1:]
home = Path.home()
work = home / "test directory's name"
work.mkdir()
runs = home / "runs"
columns = 3 if size == "3840x2160" else 2
count = 2 * columns
if size != "1920x1080":  # 1080p exercises the out-of-the-box defaults.
    windows = [
        {"command": 'pwd >> "$HOME/runs"', "cwd": str(work)},
        {"command": "false"},
    ] + [{}] * (count - 2)
    config = Path(os.environ["XDG_CONFIG_HOME"]) / "grid-term" / "config.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    profile = {"columns": columns, "windows": windows}
    config.write_text(json.dumps({"profiles": {"default": profile}}))


def terminals():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    screen.force_update()
    return [w for w in screen.get_windows() if w.get_class_group_name() == "Gnome-terminal"]


def wait_for(predicate):
    deadline = time.monotonic() + 5
    while not predicate():
        assert time.monotonic() < deadline, "timed out waiting for desktop state"
        time.sleep(0.1)


def check_grid(expected_runs):
    subprocess.run([launcher], check=True, timeout=60)
    time.sleep(0.5)  # Catch windows disappearing after a preset command exits.
    current = {tuple(w.get_geometry()): w.get_xid() for w in terminals()}
    assert len(terminals()) == count and current.keys() == expected, (current, expected)
    if size != "1920x1080":
        wait_for(runs.exists)
        assert runs.read_text().splitlines() == [str(work)] * expected_runs
    return current


args = ["mutter", "--x11", "--sm-disable"]
if os.environ["MUTTER_PLUGIN"]:
    args.append("--mutter-plugin=" + os.environ["MUTTER_PLUGIN"])
wm = subprocess.Popen(args)
try:
    screen = Wnck.Screen.get_default()
    wait_for(lambda: not terminals() and screen.get_window_manager_name())
    width, height = map(int, size.split("x"))
    assert (screen.get_width(), screen.get_height()) == (width, height)
    expected = {
        (col * (width // columns), row * (height // 2), width // columns, height // 2)
        for row in range(2)
        for col in range(columns)
    }
    first = check_grid(1)
    terminals()[0].minimize()
    terminals()[1].maximize()
    wait_for(lambda: any(w.is_minimized() for w in terminals()) and
             any(w.is_maximized() for w in terminals()))
    assert check_grid(1) == first, "relaunch duplicated or replaced a window"
    assert not any(w.is_minimized() or w.is_maximized() for w in terminals())
    top_left = min(first)
    Wnck.Window.get(first[top_left]).close(Gdk.CURRENT_TIME)
    wait_for(lambda: len(terminals()) == count - 1)
    restored = check_grid(2)
    assert restored.pop(top_left) != first.pop(top_left)
    assert restored == first, "restoration replaced a surviving window"
    print("PASS", size, count, "windows, geometry, command lifetime, reuse and recovery")
finally:
    wm.terminate()
    wm.wait(timeout=5)
PY
done
