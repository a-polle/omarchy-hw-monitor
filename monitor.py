"""One sleeping bar reader and on-demand samples. No third-party modules."""

import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

PROC = Path("/proc")
CGROUP = Path("/sys/fs/cgroup")
HWMON = Path("/sys/class/hwmon")
THERMAL = Path("/sys/class/thermal")
POWER = Path("/var/lib/power-profiles-daemon/state.ini")
TICKS = os.sysconf("SC_CLK_TCK")


def read(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def cpu_totals():
    with (PROC / "stat").open() as stream:
        # Guest time is already included in the user and nice fields.
        fields = list(map(int, stream.readline().split()[1:9]))
    return sum(fields), fields[3] + fields[4]


def memory():
    values = {}
    for line in read(PROC / "meminfo").splitlines():
        key, _, value = line.partition(":")
        if key in ("MemTotal", "MemAvailable"):
            values[key] = int(value.split()[0]) * 1024
    return values["MemTotal"] - values["MemAvailable"], values["MemTotal"]


def temperature(path):
    try:
        value = int(read(path)) / 1000
        if 0 < value < 180:
            return value
    except ValueError:
        pass
    return None


def sensors():
    for chip in HWMON.glob("hwmon*"):
        name = read(chip / "name") or chip.name
        for path in chip.glob("temp*_input"):
            label = read(path.with_name(path.name.replace("_input", "_label")))
            yield name, label or path.name.split("_")[0], path
    for zone in THERMAL.glob("thermal_zone*"):
        yield read(zone / "type") or zone.name, "", zone / "temp"


def sensor_rows():
    rows = []
    for chip, label, path in sensors():
        value = temperature(path)
        if value is not None:
            rows.append((f"{chip} {label}".strip(), value))
    return rows


def primary_sensor():
    def priority(item):
        chip, label, _ = item
        cpu = re.search("coretemp|k10temp|zenpower|cpu|soc|x86_pkg", chip, re.I)
        package = re.search("package|tctl|tdie", label, re.I)
        return (not cpu, not package)
    return next((path for _, _, path in sorted(sensors(), key=priority)
                 if temperature(path) is not None), None)


def power_profile():
    match = re.search(r"^Profile=(performance|balanced|power-saver)$", read(POWER), re.M)
    return match[1] if match else None


def watch(interval, enabled, mount):
    previous = cpu_totals()
    sensor = primary_sensor() if "heat" in enabled else None
    retry_sensor = time.monotonic() + 60
    time.sleep(0.2)
    while True:
        status = {}
        if "cpu" in enabled:
            total, idle = cpu_totals()
            delta = total - previous[0]
            if delta > 0:
                status["cpu"] = max(0, min(100, round(100 * (1 - (idle - previous[1]) / delta))))
            previous = total, idle
        if "ram" in enabled:
            status["ram"], status["total"] = memory()
        if "heat" in enabled:
            if sensor is None and time.monotonic() >= retry_sensor:
                sensor = primary_sensor()
                retry_sensor = time.monotonic() + 60
            if sensor is not None:
                status["heat"] = temperature(sensor)
                if status["heat"] is None:
                    sensor = None
        if "disk" in enabled:
            try:
                fs = os.statvfs(mount)
                status["disk"] = fs.f_bavail * fs.f_frsize
                status["size"] = fs.f_blocks * fs.f_frsize
            except OSError:
                pass
        if "power" in enabled:
            status["power"] = power_profile()
        print(json.dumps(status), flush=True)
        time.sleep(interval)


def tasks():
    for path in PROC.iterdir():
        if path.name.isdigit():
            yield path


def ram_rows():
    groups = Counter()
    for path in tasks():
        if int(path.name) == os.getpid():
            continue
        try:
            with (path / "smaps_rollup").open() as stream:
                for line in stream:
                    if line.startswith("Pss:"):
                        groups[read(path / "comm")] += int(line.split()[1]) * 1024
                        break
        except (OSError, ValueError, IndexError):
            continue
    return groups.items()


def group_path(path):
    for line in read(path / "cgroup").splitlines():
        if line.startswith("0::/"):
            parts = Path(line[3:]).parts[1:]
            if parts and ".." not in parts:
                return CGROUP.joinpath(*parts)
    return None


def cpu_sample():
    processes = {}
    groups = {}
    for path in tasks():
        # A process name can contain spaces, closing parentheses and newlines.
        prefix, _, suffix = read(path / "stat").rpartition(")")
        fields = suffix.split()
        if len(fields) < 20:
            continue
        name = prefix.partition("(")[2]
        group = group_path(path)
        key = path.name, fields[19]  # PID and start time avoid PID reuse.
        own = int(fields[11]) + int(fields[12])
        waited = int(fields[13]) + int(fields[14])
        processes[key] = name, group, own, waited
        if group and group not in groups:
            counter = read(group / "cpu.stat").split()
            groups[group] = int(counter[1]) if counter[:1] == ["usage_usec"] else None
    return processes, groups


def cpu_rows(before, after, seconds, cores):
    old, old_groups = before
    current, current_groups = after
    names = Counter()
    accounted = Counter()
    collectors = {}
    for key, (name, group, ticks, waited) in current.items():
        if key not in old or old[key][1] != group:
            continue
        used = max(0, ticks - old[key][2]) / TICKS
        if int(key[0]) != os.getpid():
            names[name] += used
        # Waited-for child time is a naming hint only. It can include CPU
        # consumed before this sample and must never be added to the total.
        reaped = waited - old[key][3]
        if reaped > collectors.get(group, (0, ""))[0]:
            collectors[group] = (reaped, name)
        accounted[group] += used

    # Linux retains the CPU time of exited workers in their cgroup. Use
    # only leaf groups so nested jobs cannot be counted twice.
    parents = {p for group in old_groups.keys() | current_groups.keys() for p in group.parents}
    for group, value in current_groups.items():
        baseline = old_groups.get(group)
        if group in parents or baseline is None or value is None:
            continue
        residual = (value - baseline) / 1e6 - accounted[group]
        if residual >= 2 / TICKS:
            label = collectors[group][1] if group in collectors else group.name
            names["↳ " + label] += residual
    return [(name, 100 * used / (seconds * cores)) for name, used in names.items()]


def sample_cpu():
    start = time.monotonic()
    before = cpu_sample()
    time.sleep(0.75)
    after = cpu_sample()
    return cpu_rows(before, after, time.monotonic() - start, os.cpu_count() or 1)


def top(rows, limit=100):
    return sorted(((name[:160], value) for name, value in rows if name and value > 0),
                  key=lambda item: item[1], reverse=True)[:limit]


def main(args):
    mode = args[0]
    if mode == "watch":
        watch(max(1, min(300, int(args[1]))), args[2].split(","), args[3])
    elif mode == "disk":
        from storage import report
        report(Path(args[1]), int(args[2]))
    else:
        rows = {"cpu": sample_cpu, "heat": sensor_rows, "ram": ram_rows}[mode]()
        print(json.dumps({"rows": top(rows)}))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except BrokenPipeError:
        pass
