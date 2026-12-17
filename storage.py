"""Estimate allocated space for local directories without elevated privileges."""

import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
import time


def candidates(root, home):
    if root != Path("/"):
        return list(root.iterdir())
    paths = [Path(p) for p in ("/usr", "/opt", "/var", "/srv")]
    if os.path.ismount("/var/log"):
        paths.append(Path("/var/log"))
    if os.path.ismount("/var/cache/pacman/pkg"):
        paths.append(Path("/var/cache/pacman/pkg"))
    if home != root:
        paths.extend(home.iterdir())
    return paths


def mounts():
    # Subvolumes on one Btrfs pool can have different st_dev values.
    devices = {}
    for line in Path("/proc/self/mountinfo").read_bytes().splitlines():
        fields = line.split()
        path = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), fields[4])
        devices[Path(os.fsdecode(path))] = fields[2]
    return devices


def device(path, devices):
    return next(devices[p] for p in (path, *path.parents) if p in devices)


def scan(root, home):
    devices = mounts()
    fs_id = device(root, devices)
    paths = []
    for path in candidates(root, home):
        try:
            if not path.is_symlink() and device(path, devices) == fs_id and path.exists():
                paths.append(os.fsencode(path))
        except OSError:
            continue
    if not paths:
        return []
    # NUL framing preserves spaces, tabs and newlines without a shell or ARG_MAX.
    result = subprocess.run(
        ["ionice", "-c3", "nice", "-n", "15", "du", "-sxB1", "-0", "--files0-from=-"],
        input=b"\0".join(paths) + b"\0", stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, timeout=90,
    )
    rows = []
    for record in result.stdout.split(b"\0"):
        if record:
            size, path = record.split(b"\t", 1)
            name = os.fsdecode(path)
            if name.startswith(str(home) + "/"):
                name = "~" + name[len(str(home)):]
            if int(size):
                rows.append((name[:160], int(size)))
    # du can return partial totals when directories are private.
    return sorted(rows, key=lambda row: row[1], reverse=True)[:5]


def report(root, hours):
    root = root.resolve(strict=True)
    directory = Path(os.environ["XDG_RUNTIME_DIR"]) / "omarchy-hw-monitor"
    directory.mkdir(mode=0o700, exist_ok=True)
    key = hashlib.sha256(os.fsencode(root)).hexdigest()
    cache = directory / (key + ".json")
    with (directory / (key + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            saved = json.loads(cache.read_text())
            if time.time() - saved["time"] < hours * 3600:
                print(json.dumps(saved))
                return
            print(json.dumps(saved), flush=True)
        except (OSError, ValueError, TypeError, KeyError):
            pass
        try:
            rows = scan(root, Path.home())
        except subprocess.TimeoutExpired:
            print(json.dumps({"error": "timeout"}))
            return
        data = {"rows": rows, "time": int(time.time())}
        if rows:
            with tempfile.NamedTemporaryFile(dir=directory, mode="w", delete=False) as tmp:
                json.dump(data, tmp)
            os.replace(tmp.name, cache)
        print(json.dumps(data))
