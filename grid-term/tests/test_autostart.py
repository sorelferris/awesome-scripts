import os
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from grid_term.autostart import manage


class AutostartTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / "custom config"
        self.desktop = self.root / "autostart/grid-term.desktop"
        self.plist = self.home / "Library/LaunchAgents/org.pypi.grid-term.plist"
        env = patch.dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.root))
        env.start()
        self.addCleanup(env.stop)

    @patch.object(sys, "platform", "linux")
    def test_on_replaces_profile_and_off_is_idempotent(self):
        self.assertIn("off", manage("status", "default"))
        self.assertFalse(self.root.exists())
        manage("on", "default")
        manage("on", "work_2")
        self.assertIn("work_2", manage("status", "default"))
        self.assertEqual(list(self.desktop.parent.iterdir()), [self.desktop])
        self.assertEqual(self.desktop.stat().st_mode & 0o777, 0o600)
        self.assertIn("off", manage("off", "default"))
        self.assertIn("off", manage("off", "default"))
        self.assertFalse(self.desktop.exists())

    @patch.object(sys, "platform", "linux")
    def test_desktop_exec_escapes_both_quoting_layers(self):
        with patch.object(sys, "executable", '/path with $"%f`\\/python'):
            manage("on", "-daily")
        lines = self.desktop.read_text().splitlines()
        self.assertIn("Path=/", lines)
        self.assertIn(
            r'Exec="/path with \\$\\"%%f\\`\\\\/python" -m grid_term --profile=-daily',
            lines,
        )
        self.assertIn("-daily", manage("status", "default"))

    @patch.object(sys, "platform", "linux")
    def test_bad_paths_and_profile_are_rejected_before_changes(self):
        with self.assertRaises(RuntimeError):
            manage("on", "name\nExec=hello")
        for exe in ("/path\nwith newline", "/has=equals/python"):
            with patch.object(sys, "executable", exe), self.assertRaises(RuntimeError):
                manage("on", "default")
        self.assertFalse(self.desktop.exists())

    @patch.object(sys, "platform", "linux")
    def test_uses_default_for_relative_xdg_config_home(self):
        os.environ["XDG_CONFIG_HOME"] = "relative"
        manage("on", "default")
        self.assertTrue((self.home / ".config/autostart/grid-term.desktop").exists())

    @patch.object(sys, "platform", "darwin")
    def test_launch_agent_preserves_venv_and_config_location(self):
        state = str(self.home / "state")
        os.environ["XDG_STATE_HOME"] = state
        venv = self.home / "env & tools" / "python"
        venv.parent.mkdir()
        venv.symlink_to(sys.executable)
        with patch.object(sys, "executable", str(venv)):
            manage("on", "work")
        job = plistlib.loads(self.plist.read_bytes())
        self.assertEqual(job["Label"], self.plist.stem)
        self.assertIs(job["RunAtLoad"], True)
        self.assertEqual(job["WorkingDirectory"], "/")
        self.assertEqual(job["LimitLoadToSessionType"], "Aqua")
        self.assertEqual(job["EnvironmentVariables"]["XDG_CONFIG_HOME"], str(self.root))
        self.assertEqual(job["EnvironmentVariables"]["XDG_STATE_HOME"], state)
        self.assertEqual(
            job["ProgramArguments"], [str(venv), "-m", "grid_term", "--profile=work"]
        )
        self.assertIn("work", manage("status", "default"))
        manage("off", "default")
        self.assertFalse(self.plist.exists())

    def test_foreign_files_and_symlinks_are_untouched(self):
        for platform, path in (("linux", self.desktop), ("darwin", self.plist)):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform):
                path.parent.mkdir(parents=True)
                path.write_bytes(b"unrelated")
                for action in ("on", "off"):
                    with self.assertRaises(RuntimeError):
                        manage(action, "default")
                    self.assertEqual(path.read_bytes(), b"unrelated")
                path.unlink()
                path.symlink_to(self.home / "missing")
                for action in ("on", "off"):
                    with self.assertRaises(RuntimeError):
                        manage(action, "default")
                    self.assertTrue(path.is_symlink())
