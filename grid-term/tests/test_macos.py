import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from grid_term import macos
from grid_term.config import Config, Window


class MacOSTests(unittest.TestCase):
    def test_commands_are_data_and_empty_windows_only_change_directory(self):
        cwd = "/tmp/path ' with $(date)"
        command = "printf '%s' \"$PWD\" | cat"
        config = Config((Window(command, cwd), Window(cwd="/tmp")), columns=2)
        state = {"session": "123:0", "slots": [{"id": 5, "tty": "tty1"}]}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(macos, "state_dir", return_value=Path(tmp)),
            patch.object(subprocess, "run") as run,
        ):
            run.side_effect = [
                subprocess.CompletedProcess([], 0, "[10, 20, 900, 600]"),
                subprocess.CompletedProcess([], 0, json.dumps({"state": state})),
            ]
            macos.launch("work", config)
            self.assertNotIn(command, str(run.call_args.args))
            request = json.loads(run.call_args.kwargs["input"])
            a, b = request["jobs"]
            self.assertEqual(
                shlex.split(a["line"]), ["cd", "--", cwd, "&&", "$SHELL", "-ic", command]
            )
            self.assertEqual(b["line"], "cd -- /tmp")
            self.assertEqual(b["bounds"], {"x": 460, "y": 20, "width": 450, "height": 600})
            (cache,) = Path(tmp).glob("*.json")
            self.assertEqual(json.loads(cache.read_text()), state)

    def test_automation_error_saves_partial_progress_and_suggests_permission(self):
        state = {"session": "1:0", "slots": [{"id": 7, "tty": "tty3"}]}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(macos, "state_dir", return_value=Path(tmp)),
            patch.object(macos, "_run") as run,
        ):
            run.side_effect = [
                (0, 0, 1200, 800),
                {"error": "Error -1743", "state": state},
                (0, 0, 1200, 800),
                {"state": state},
            ]
            with self.assertRaisesRegex(RuntimeError, "Privacy & Security"):
                macos.launch("work", Config())
            macos.launch("work", Config())
            self.assertEqual(run.call_args.args[1]["state"], state)

    def test_timeout_has_actionable_error(self):
        with (
            patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("cmd", 90)),
            self.assertRaisesRegex(RuntimeError, "Timed out"),
        ):
            macos._run(macos._SCREEN)

    @unittest.skipUnless(sys.platform == "darwin", "requires JavaScript for Automation")
    def test_jxa_reuses_matching_sessions_without_touching_foreign_windows(self):
        # Exercise the actual JXA logic against an in-memory Terminal stand-in.
        script = (
            macos._ARRANGE
            + """
        const windows = [], commands = []
        function create(tty) {
            const id = windows.length + 1
            const tab = {tty: () => tty}
            windows.push({id: () => id, tabs: () => [tab], miniaturized: () => false})
            return tab
        }
        const term = {
            windows: () => windows, activate: () => {},
            doScript: line => { commands.push(line); return create("tty" + windows.length) }
        }
        create("foreign")
        const jobs = [{line:"first", bounds:1}, {line:"second", bounds:2}]
        const a = arrange(term, "one", {state:{}, jobs})
        jobs[0].bounds = 3
        const b = arrange(term, "one", {state:a.state, jobs})
        windows[2].tabs = () => [{tty: () => "reusedID"}]
        const c = arrange(term, "one", {state:b.state, jobs})
        const d = arrange(term, "two", {state:c.state, jobs})
        JSON.stringify([commands, windows.map(w => w.bounds), d.error])
        """
        )
        commands, bounds, error = macos._run(script)
        self.assertIsNone(error)
        self.assertEqual(commands, ["first", "second", "second", "first", "second"])
        self.assertEqual(bounds, [None, 3, 2, 2, 3, 2])
