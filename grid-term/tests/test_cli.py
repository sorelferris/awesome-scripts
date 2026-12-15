import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from grid_term import cli, config
from grid_term.layout import automatic_zoom, rectangles


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            HOME=tmp.name,
            XDG_CONFIG_HOME=tmp.name,
            XDG_STATE_HOME=str(self.root / "state"),
        )
        env.start()
        self.addCleanup(env.stop)
        self.path = config.config_path()

    def invoke(self, *options, answers=(), code=0):
        out, err = io.StringIO(), io.StringIO()
        with (
            redirect_stdout(out),
            redirect_stderr(err),
            patch("sys.stdin", io.StringIO("".join(a + "\n" for a in answers))),
        ):
            result = cli.main(options)
        self.assertEqual(result, code, (out.getvalue(), err.getvalue()))
        return out.getvalue() + err.getvalue()

    def test_default_is_four_empty_shells_without_state_writes(self):
        with patch.object(cli, "launch") as launch:
            self.assertEqual(self.invoke("--dry-run").count("[shell]"), 4)
            launch.assert_not_called()
            self.invoke()
            launch.assert_called_once_with("default", config.Config())
        self.assertEqual(list(self.root.iterdir()), [])

    @patch.object(sys, "platform", "linux")
    def test_editor_retries_invalid_entries_and_preserves_other_profiles(self):
        cmd = """printf '%s' "$PWD" | cat"""
        self.invoke(
            "--config",
            "-p",
            "work",
            answers=["17", "2", "3", "2", "nan", "0.9", cmd, "absent", "~", "", "", "y"],
        )
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        selected = config.load_profiles()["work"]
        self.assertEqual(selected, config.Config((config.Window(cmd), config.Window()), 2, 0.9))
        self.assertIn("work", self.invoke("--list"))
        self.assertIn(cmd, self.invoke("-p", "work", "-n"))
        self.invoke("-c", answers=["1", "", "", "top", "", ""])
        self.assertEqual(config.load_profiles()["work"], selected)
        self.invoke("-c", "-p", "work", answers=["1", "", "", "-", "", "yes"])
        self.assertEqual(config.load_profiles()["work"].windows, (config.Window(),))
        self.assertIn("top", self.invoke("-n"))

    @patch.object(sys, "platform", "darwin")
    def test_config_no_save_on_cancel_or_eof(self):
        self.invoke("--config", answers=["1", "", "pwd", "", "n"])
        self.assertFalse(self.path.exists())
        self.invoke("--config", answers=["1", ""], code=130)
        self.assertFalse(self.path.exists())

    def test_profile_import_needs_explicit_confirmation_and_never_runs(self):
        file = self.root / "profile.json"
        raw = {"windows": [{"command": "echo hello"}, {}]}
        file.write_text(json.dumps(raw))
        with patch.object(cli, "launch") as launch:
            self.assertIn("echo hello", self.invoke("--import", str(file), answers=[""]))
            self.assertFalse(self.path.exists())
            self.invoke("--import", str(file), "-p", "dev", answers=["y"])
            exported = json.loads(self.invoke("-p", "dev", "--export"))
            self.assertEqual(config.parse_profile(exported), config.parse_profile(raw))
            self.assertNotIn("dev", exported)
            launch.assert_not_called()

    def test_missing_import_directory_cannot_replace_profile(self):
        config.save_profiles({"default": config.Config()})
        before = self.path.read_bytes()
        file = self.root / "bad.json"
        file.write_text(json.dumps({"windows": [{"cwd": "~/absent"}]}))
        self.assertIn("does not exist", self.invoke("--import", str(file), answers=["y"], code=1))
        self.assertEqual(self.path.read_bytes(), before)

    def test_concurrent_edits_preserve_unrelated_profiles_and_detect_conflicts(self):
        def other_edit(*_):
            config.save_profiles({"dev": config.Config((config.Window("top"),))})
            return config.Config((config.Window("pwd"),))

        with patch.object(cli, "edit", other_edit):
            self.invoke("-c")
            self.assertIn("top", self.invoke("-p", "dev", "-n"))
            self.assertIn("pwd", self.invoke("-n"))
            self.assertIn("changed", self.invoke("-c", code=1))
            self.assertIn("top", self.invoke("-p", "dev", "-n"))

    def test_corrupt_configuration_is_never_overwritten_or_executed(self):
        self.path.parent.mkdir()
        self.path.write_text("{")
        self.assertIn(str(self.path), self.invoke("--config", code=1))
        self.assertEqual(self.path.read_text(), "{")
        with patch.object(cli, "launch") as launch:
            self.invoke(code=1)
            launch.assert_not_called()
        self.assertIn("off", self.invoke("--autostart", "off"))

    def test_bad_input_is_rejected(self):
        for data in [
            [],
            {},
            {"windows": []},
            {"windows": [{}] * 17},
            {"windows": [None]},
            {"windows": [{}], "columns": True},
            {"windows": [{}], "columns": 2},
            {"windows": [{}], "zoom": 2.1},
            {"windows": [{}], "zoom": True},
            {"windows": [{"cwd": "relative"}]},
            {"windows": [{"command": []}]},
            {"windows": [{"command": "bad\nline"}]},
            {"windows": [{"command": "bad\x1b[2J"}]},
            {"windows": [{"typo": 3}]},
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                config.parse_profile(data)
        for name in ("../dir", "dev 2", "a" * 41, ""):
            self.invoke("--config", "--profile", name, code=1)
        self.assertIn("Unknown profile", self.invoke("-p", "unconfigured", code=1))

    @patch.object(sys, "platform", "darwin")
    def test_directories_checked_before_opening_and_reentrant_launch_blocked(self):
        cfg = config.Config((config.Window(), config.Window(cwd="~/missing")))
        config.save_profiles({"default": cfg})
        with patch("grid_term.macos.launch") as backend:
            self.assertIn("window 2", self.invoke(code=1))
            backend.assert_not_called()
            config.save_profiles({"default": config.Config()})
            backend.side_effect = lambda *_: self.assertIn("in progress", self.invoke(code=1))
            self.invoke()
            backend.assert_called_once()
            self.assertEqual(backend.call_args.args[1].windows[0].cwd, str(self.root))

    @patch.object(sys, "platform", "linux")
    def test_headless_and_wayland_have_clear_errors_but_dry_run_works(self):
        with patch.dict(os.environ, {"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":1"}):
            self.assertIn("Wayland", self.invoke(code=1))
            self.invoke("--dry-run")
        with patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11", "DISPLAY": ""}):
            self.assertIn("X11", self.invoke(code=1))


class LayoutTests(unittest.TestCase):
    def test_original_grid_and_auto_zoom(self):
        self.assertEqual(
            rectangles((66, 32, 2494, 1408), 4, None),
            [
                (66, 32, 1247, 704),
                (1313, 32, 1247, 704),
                (66, 736, 1247, 704),
                (1313, 736, 1247, 704),
            ],
        )
        for w, h, zoom in [
            (1280, 720, 0.6),
            (1920, 1080, 0.675),
            (3440, 1440, 0.9),
            (3840, 2160, 1.35),
            (7680, 4320, 1.8),
        ]:
            self.assertAlmostEqual(automatic_zoom(w, h), zoom)

    def test_no_holes_or_overlaps_even_for_short_rows_and_odd_sizes(self):
        for n in range(1, 17):
            for cols in [None, *range(1, n + 1)]:
                cells = rectangles((-22, 7, 47, 33), n, cols)
                self.assertEqual(len(cells), n)
                covered = {
                    (i, j)
                    for x, y, w, h in cells
                    for i in range(x, x + w)
                    for j in range(y, y + h)
                }
                self.assertEqual(covered, {(i, j) for i in range(-22, 25) for j in range(7, 40)})
                self.assertEqual(sum(w * h for _, _, w, h in cells), len(covered))
