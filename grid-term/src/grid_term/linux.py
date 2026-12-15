"""GNOME Terminal on X11. Use EWMH directly so pip can install all Python dependencies."""

import os
import shutil
import subprocess
import time

from Xlib import X, Xatom, Xutil, display, error
from Xlib.protocol.event import ClientMessage

from .config import Config, Window
from .layout import Rect, automatic_zoom, rectangles


def _open(role: str, win: Window, zoom: float) -> None:
    args = [
        "gnome-terminal",
        "--window",
        f"--role={role}",
        f"--zoom={zoom:.4f}",
        f"--working-directory={win.cwd}",
    ]
    if win.command:
        # Separate argv fields keep shell syntax out of the wrapper. Even explicit
        # 'exit' or a failed command should return the window to a usable shell.
        shell = os.environ.get("SHELL") or "/bin/sh"
        args += ["--", "/bin/sh", "-c", '"$1" -ic "$2"; exec "$1" -i', role, shell, win.command]
    try:
        subprocess.run(args, check=True, timeout=20)
    except subprocess.SubprocessError as exc:
        raise RuntimeError(f"Could not open {role} in GNOME Terminal.") from exc


def _workarea(monitor: Rect, areas) -> Rect:
    """Clip desktop work areas to the primary monitor, ignoring other outputs."""
    x, y, w, h = monitor
    for a, b, width, height in zip(*[iter(areas)] * 4):
        left, top = max(a, x), max(b, y)
        right, bottom = min(a + width, x + w), min(b + height, y + h)
        if right > left and bottom > top:
            return left, top, right - left, bottom - top
    return monitor


def _scale_from_settings(settings: bytes) -> int:
    # XSETTINGS stores the value after a padded name and a 4-byte change serial.
    name = b"Gdk/WindowScalingFactor"
    offset = settings.find(name)
    if offset >= 4 and settings[offset - 4] == 0:
        start = offset + ((len(name) + 3) & ~3) + 4
        order = "little" if settings[0] == X.LSBFirst else "big"
        return max(1, int.from_bytes(settings[start : start + 4], order))
    return 1


class Desktop:
    def __init__(self, connection):
        self.display = connection
        self.root = connection.screen().root
        self.atom = connection.get_atom

    def values(self, window, name: str):
        prop = window.get_full_property(self.atom(name), X.AnyPropertyType)
        return list(prop.value) if prop and prop.format == 32 else []

    def scale(self) -> int:
        override = os.getenv("GDK_SCALE", "")
        if override.isdecimal() and int(override):
            return int(override)
        screen = self.display.get_default_screen()
        owner = self.display.get_selection_owner(self.atom(f"_XSETTINGS_S{screen}"))
        if owner:
            prop = owner.get_full_property(self.atom("_XSETTINGS_SETTINGS"), X.AnyPropertyType)
            if prop and prop.format == 8:
                return _scale_from_settings(prop.value)
        return 1

    def primary(self) -> Rect:
        if hasattr(self.root, "xrandr_get_monitors"):
            monitors = self.root.xrandr_get_monitors().monitors
            if monitors:
                m = next((m for m in monitors if m.primary), monitors[0])
                return m.x, m.y, m.width_in_pixels, m.height_in_pixels
        geo = self.root.get_geometry()
        return 0, 0, geo.width, geo.height

    def area(self) -> Rect:
        desk = (self.values(self.root, "_NET_CURRENT_DESKTOP") or [0])[0]
        areas = self.values(self.root, f"_GTK_WORKAREAS_D{desk}")
        if not areas:
            areas = self.values(self.root, "_NET_WORKAREA")[desk * 4 : desk * 4 + 4]
        return _workarea(self.primary(), areas)

    def windows(self, roles):
        found = {}
        for xid in self.values(self.root, "_NET_CLIENT_LIST"):
            win = self.display.create_resource_object("window", xid)
            try:
                role = win.get_full_text_property(self.atom("WM_WINDOW_ROLE"))
                if role in roles and (win.get_wm_class() or ("", ""))[1] == "Gnome-terminal":
                    found[role] = win
            except error.BadWindow:
                continue
        return found

    def send(self, win, message: str, *values: int) -> None:
        data = [n & 0xFFFFFFFF for n in values]
        event = ClientMessage(window=win, client_type=self.atom(message), data=(32, data))
        self.root.send_event(
            event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask
        )

    def timestamp(self) -> int:
        # Activation needs server time. A property event on our own unmapped
        # window supplies it without touching any application window.
        probe = self.root.create_window(
            0, 0, 1, 1, 0, 0, X.InputOnly, event_mask=X.PropertyChangeMask
        )
        try:
            probe.change_property(Xatom.WM_NAME, Xatom.STRING, 8, b"grid-term")
            self.display.sync()
            while self.display.pending_events():
                event = self.display.next_event()
                if event.type == X.PropertyNotify and event.window.id == probe.id:
                    return event.time
            return X.CurrentTime
        finally:
            probe.destroy()

    def reveal(self, win, desktop: int, timestamp: int) -> None:
        # A window with the right geometry may be buried or on another workspace.
        workspace = self.values(win, "_NET_WM_DESKTOP")
        if workspace and workspace[0] not in (desktop, 0xFFFFFFFF):
            self.send(win, "_NET_WM_DESKTOP", desktop, 2, 0, 0, 0)
        self.send(win, "_NET_ACTIVE_WINDOW", 2, timestamp, 0, 0, 0)

    def position(self, win, cell: Rect) -> bool:
        states = self.values(win, "_NET_WM_STATE")
        maximized = [self.atom("_NET_WM_STATE_MAXIMIZED_" + axis) for axis in ("HORZ", "VERT")]
        if any(flag in states for flag in maximized):
            self.send(win, "_NET_WM_STATE", 0, *maximized, 2, 0)
        fullscreen = self.atom("_NET_WM_STATE_FULLSCREEN")
        if fullscreen in states:
            self.send(win, "_NET_WM_STATE", 0, fullscreen, 0, 2, 0)
        if self.atom("_NET_WM_STATE_HIDDEN") in states:
            win.map()
            return False

        # GTK client-side shadows extend *outside* the visible frame. Traditional
        # decorations have the opposite sign. X11 expects the client rectangle.
        frame = self.values(win, "_NET_FRAME_EXTENTS")
        if not frame:
            frame = [-v for v in self.values(win, "_GTK_FRAME_EXTENTS")]
        left, right, top, bottom = frame or (0, 0, 0, 0)
        x, y, w, h = cell
        target = (x + left, y + top, w - left - right, h - top - bottom)
        geo = win.get_geometry()
        pos = self.root.translate_coords(win, 0, 0)
        if (pos.x, pos.y, geo.width, geo.height) == target:
            return True

        # Retain the terminal's minimum size but allow resizing between character cells.
        hints = self.values(win, "WM_NORMAL_HINTS")
        if hints and hints[0] & Xutil.PResizeInc:
            hints[0] &= ~Xutil.PResizeInc
            win.change_property(Xatom.WM_NORMAL_HINTS, Xatom.WM_SIZE_HINTS, 32, hints)
        flags = X.NorthWestGravity | (0xF << 8) | (2 << 12)
        self.send(win, "_NET_MOVERESIZE_WINDOW", flags, *target)
        return False

    def restore(self, profile: str, config: Config) -> None:
        deadline = time.monotonic() + 30
        while not self.values(self.root, "_NET_SUPPORTING_WM_CHECK"):
            if time.monotonic() >= deadline:
                raise RuntimeError("Timed out waiting for the X11 window manager.")
            time.sleep(0.25)

        roles = [f"grid-term-{profile}-{i + 1}" for i in range(len(config.windows))]
        existing = self.windows(roles)
        desktop = (self.values(self.root, "_NET_CURRENT_DESKTOP") or [0])[0]
        timestamp = self.timestamp() if existing else 0
        for role, win in list(existing.items()):
            try:
                self.reveal(win, desktop, timestamp)
            except error.BadWindow:
                del existing[role]
        self.display.flush()
        width, height = self.primary()[2:]
        scale = self.scale()
        zoom = config.zoom or automatic_zoom(width // scale, height // scale)
        for role, win in zip(roles, config.windows):
            if role not in existing:
                _open(role, win, zoom)

        # The desktop panels and decorations may still change during login.
        deadline = time.monotonic() + 12
        stable_for = 0.5 if existing else 1.5
        stable_since = time.monotonic()
        while time.monotonic() < deadline:
            windows = self.windows(roles)
            cells = rectangles(self.area(), len(roles), config.columns)
            for role, cell in zip(roles, cells):
                try:
                    if role not in windows or not self.position(windows[role], cell):
                        stable_since = time.monotonic()
                except error.BadWindow:
                    stable_since = time.monotonic()
            self.display.flush()
            if time.monotonic() - stable_since >= stable_for:
                return
            time.sleep(0.15)
        raise RuntimeError("Could not tile all windows. Check GNOME X11, window count and zoom.")


def launch(profile: str, config: Config) -> None:
    if not shutil.which("gnome-terminal"):
        raise RuntimeError(
            "GNOME Terminal is required. On Ubuntu: sudo apt install gnome-terminal"
        )
    try:
        connection = display.Display()
        try:
            Desktop(connection).restore(profile, config)
        finally:
            connection.close()
    except (error.DisplayError, error.XError, error.ConnectionClosedError) as exc:
        raise RuntimeError(f"X11 error: {exc}") from exc
