"""Tile native Terminal.app windows using macOS JavaScript for Automation."""

import json
import shlex
import subprocess

from .config import Config, state_dir, write_json
from .layout import rectangles

# NSScreen uses a bottom-left origin. Terminal's bounds use the upper left.
_SCREEN = """
ObjC.import("AppKit")
const screen = $.NSScreen.screens.firstObject
if (!screen.frame) throw Error("No primary display. Log in to a macOS desktop.")
const area = screen.visibleFrame
JSON.stringify([area.origin.x, screen.frame.size.height - area.size.height - area.origin.y,
                area.size.width, area.size.height].map(Math.round))
"""

# Titles change as shells run commands. Match both an application-scoped
# window ID and a live tab's TTY, and never type into an existing session.
_ARRANGE = """
function arrange(term, session, input) {
    const old = input.state
    const slots = old.session === session ? old.slots : []
    const state = {session, slots}
    try {
        input.jobs.forEach((job, i) => {
            const saved = slots[i]
            let win = saved && term.windows().find(w =>
                w.id() === saved.id && w.tabs().some(t => t.tty() === saved.tty))
            if (!win) {
                const tab = term.doScript(job.line)
                const tty = tab.tty()
                win = tty && term.windows().find(w => w.tabs().some(t => t.tty() === tty))
                if (!win) throw Error("Cannot locate the new Terminal tab.")
                slots[i] = {id: win.id(), tty}
            }
            if (win.miniaturized()) win.miniaturized = false
            win.bounds = job.bounds
            win.frontmost = true
        })
        term.activate()
        return {state}
    } catch (error) {
        // Preserve windows created before a positioning or automation error.
        return {state, error: String(error)}
    }
}
"""

_TERMINAL = (
    _ARRANGE
    + """
ObjC.import("AppKit")
const data = $.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile
const text = $.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding)
const input = JSON.parse(ObjC.unwrap(text))
const bundle = "com.apple.Terminal"
const term = Application(bundle)
term.launch()
const proc = $.NSRunningApplication.runningApplicationsWithBundleIdentifier(bundle).firstObject
if (!proc.processIdentifier) throw Error("Cannot start Terminal.app.")
const session = proc.processIdentifier + ":" + (proc.launchDate.timeIntervalSince1970 || 0)
JSON.stringify(arrange(term, session, input))
"""
)


def _run(script: str, data=None):
    # Pass commands as JSON over stdin, outside the script and process arguments.
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-l", "JavaScript", "-e", script],
            input=json.dumps(data),
            text=True,
            capture_output=True,
            timeout=90,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Timed out waiting for macOS automation.") from exc
    if result.returncode:
        _fail(result.stderr.strip())
    return json.loads(result.stdout)


def _fail(message: str) -> None:
    if "-1743" in message or "not authorized" in message.lower():
        raise RuntimeError(
            "Allow control of Terminal.app in System Settings > Privacy & Security > Automation."
        )
    raise RuntimeError(f"macOS automation failed: {message}")


def launch(profile: str, config: Config) -> None:
    # macOS filesystems are typically case-insensitive. Keep Dev and dev separate.
    path = state_dir() / f"macos-{profile.encode().hex()}.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    area = tuple(_run(_SCREEN))
    cells = rectangles(area, len(config.windows), config.columns)
    jobs = []
    for window, (x, y, width, height) in zip(config.windows, cells):
        line = "cd -- " + shlex.quote(window.cwd)
        if window.command:
            line += ' && "$SHELL" -ic ' + shlex.quote(window.command)
        jobs.append({"line": line, "bounds": {"x": x, "y": y, "width": width, "height": height}})
    result = _run(_TERMINAL, {"state": state, "jobs": jobs})
    write_json(path, result["state"])
    if "error" in result:
        _fail(result["error"])
