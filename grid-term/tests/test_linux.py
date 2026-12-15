import importlib.util
import os
import subprocess
import unittest
from unittest.mock import patch

from grid_term.config import Window

if importlib.util.find_spec("Xlib"):
    from grid_term import linux


@unittest.skipUnless(importlib.util.find_spec("Xlib"), "requires python-xlib")
class X11Tests(unittest.TestCase):
    def test_primary_panel_excludes_other_monitor(self):
        monitor = 1920, 0, 2560, 1440
        self.assertEqual(
            linux._workarea(monitor, [0, 0, 1920, 1080, 1986, 32, 2494, 1408]),
            (1986, 32, 2494, 1408),
        )
        self.assertEqual(linux._workarea(monitor, [0, 32, 4480, 1408]), (1920, 32, 2560, 1408))
        self.assertEqual(linux._workarea(monitor, []), monitor)

    def test_logical_scale(self):
        for order in ("little", "big"):
            blob = bytes([int(order == "big")]) + bytes(11)
            blob += b"\0\0" + (23).to_bytes(2, order) + b"Gdk/WindowScalingFactor\0"
            blob += bytes(4) + (2).to_bytes(4, order)
            self.assertEqual(linux._scale_from_settings(blob), 2)

    def test_literal_command_passed_as_one_argument(self):
        win = Window("""printf '%s' "a b" | cat""", "/tmp/test's dir")
        with patch.object(subprocess, "run") as run, patch.dict(os.environ, SHELL="/bin/bash"):
            linux._open("grid-term-test-1", win, 0.9)
            args = run.call_args.args[0]
            self.assertIn("--zoom=0.9000", args)
            self.assertIn("--working-directory=" + win.cwd, args)
            self.assertEqual(args[-2:], ["/bin/bash", win.command])
            linux._open("grid-term-test-2", Window(), 1.35)
            self.assertNotIn("--", run.call_args.args[0])
