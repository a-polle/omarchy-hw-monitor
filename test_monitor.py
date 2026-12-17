import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import monitor
import storage


class CpuTests(unittest.TestCase):
    def test_exited_workers_and_renamed_process(self):
        group = Path("/example/build.scope")
        before = ({("10", "1"): ("old", group, 500, 0)}, {group: 100})
        after = ({("10", "1"): ("xargs", group, 500 + monitor.TICKS, 99999)},
                 {group: 3000100})
        self.assertEqual(dict(monitor.cpu_rows(before, after, 1, 4)),
                         {"xargs": 25.0, "↳ xargs": 50.0})

    def test_nested_groups_and_pid_reuse(self):
        group = Path("/session/job")
        before = ({("10", "1"): ("old", group, 0, 0)}, {group: 0, group.parent: 0})
        after = ({("10", "2"): ("new", group, 900, 0)},
                 {group: 1000000, group.parent: 1000000})
        self.assertEqual(monitor.cpu_rows(before, after, 1, 2), [("↳ job", 50.0)])

    def test_plain_proc_and_group_by_name(self):
        before = ({(pid, "1"): ("app", None, 9, 0) for pid in ["1", "2"]}, {})
        after = ({(pid, "1"): ("app", None, 9 + monitor.TICKS, 0) for pid in ["1", "2"]}, {})
        self.assertEqual(monitor.cpu_rows(before, after, 1, 4), [("app", 50.0)])

    def test_unreadable_and_missing_counters(self):
        group = Path("/job")
        self.assertEqual(monitor.cpu_rows(({}, {group: None}), ({}, {group: 88}), 1, 2), [])


class ReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_cpu_sensor_priority_and_missing_input(self):
        with patch.object(monitor, "HWMON", self.root), patch.object(monitor, "THERMAL", self.root):
            self.assertIsNone(monitor.primary_sensor())
            for name, label in [("nvme", "Composite"), ("k10temp", "Tctl")]:
                chip = self.root / ("hwmon-" + name)
                chip.mkdir()
                (chip / "name").write_text(name)
                (chip / "temp1_input").write_text("52125")
                (chip / "temp1_label").write_text(label)
            self.assertEqual(monitor.primary_sensor(), chip / "temp1_input")
            self.assertEqual(len(monitor.sensor_rows()), 2)

    def test_pss_and_literal_names(self):
        for pid in ["10", "11", "12"]:
            path = self.root / pid
            path.mkdir()
            (path / "comm").write_text("<b>test</b>")
            if pid != "12":
                (path / "smaps_rollup").write_text("Pss: 128 kB\n")
        with patch.object(monitor, "PROC", self.root):
            self.assertEqual(monitor.top(monitor.ram_rows()), [("<b>test</b>", 262144)])
        qml = Path(__file__).with_name("Snapshot.qml").read_text()
        self.assertIn("textFormat: Text.PlainText", qml)
        self.assertNotIn("Text.AutoText", qml)

    def test_storage_paths_and_cache(self):
        directory = self.root / "data"
        directory.mkdir()
        (directory / "a\tb\nc").write_bytes(b"A" * 8192)
        with patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.root)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                storage.report(directory, 24)
                with patch.object(storage, "scan", side_effect=AssertionError):
                    storage.report(directory, 24)
            first, second = map(json.loads, out.getvalue().splitlines())
            self.assertEqual(first, second)
            self.assertTrue(first["rows"][0][0].endswith("a\tb\nc"))

    def test_mount_boundaries(self):
        mapping = {Path("/"): b"0:1", Path("/home"): b"0:1", Path("/home/usb"): b"8:1"}
        self.assertEqual(storage.device(Path("/home/user/data"), mapping), mapping[Path("/")])
        self.assertEqual(storage.device(Path("/home/usb/data"), mapping), b"8:1")

    def test_limit_and_order(self):
        self.assertEqual([v for _, v in monitor.top(((str(i), i) for i in range(8)), 5)],
                         [7, 6, 5, 4, 3])
        self.assertEqual(len(monitor.top((str(i), i + 1) for i in range(150))), 100)


if __name__ == "__main__":
    unittest.main()
