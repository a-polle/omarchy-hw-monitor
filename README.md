# Hardware Monitor for Omarchy

Click a reading in the bar to see the five busiest CPU users, largest memory users, hottest sensors or largest storage locations. Click **Show 5 more** to extend the CPU, memory or sensor list up to 100 rows. Scroll when the list reaches the edge of the screen. Click again or outside the card to close it.

![Hardware Monitor bar and CPU dropdown with sample readings](preview.png)

## Install

Review the code before enabling it. Omarchy plugins run with your user permissions.

```sh
omarchy plugin add https://github.com/a-polle/omarchy-hw-monitor.git --enable
```

Tested with Omarchy 4.6.1. The plugin uses the built-in bar and follows your theme. On a vertical bar, hover over an icon to see its reading.

## What the readings mean

| Button | Bar value | Click |
| --- | --- | --- |
| Power | Current profile, if available | Cycle through power saver, balanced and performance |
| Temperature | CPU package when available, otherwise a readable sensor | Show the hottest sensor readings in °C |
| CPU | Busy percentage across all logical CPUs | Take a fresh sample over about 0.75 seconds |
| Memory | Total minus available memory | Rank readable processes by proportional memory usage |
| Storage | Free space available to your user | Estimate allocated space by location |

The bar uses G for GiB and T for TiB. It runs one sleeping Python reader per widget instance. Rankings run only on click. The plugin sends no data over the network.

**CPU.** Processes with the same name share one row. Each percentage is a share of the whole machine. A fully busy thread on an eight-thread machine uses about 12.5%. The bar and dropdown sample different time intervals.

Linux control groups (cgroup v2) can retain CPU time after workers exit. An arrow (↳) marks CPU time left over after subtracting measured processes from a group total. The name is a hint from the parent that collected the most child CPU time, or the group name if no parent is identifiable. An arrow gives an estimate for the group. Work in a group that disappears between samples can still be missed.

**Memory.** The dropdown splits shared pages among the processes using them. The kernel, caches and processes you cannot inspect can make the bar total higher than the listed rows combined.

**Temperature.** Multiple sensors may report the same part. Their temperatures do not measure how much heat each process produces.

**Storage.** The default view compares top-level entries in your home directory with selected system directories on the root filesystem, including /usr, /opt, /srv and /var. Separate home filesystems are excluded. Set `diskPath` to an absolute directory to compare its immediate children instead. Permissions, snapshots, shared extents and compression can affect the estimates.

The first click runs a low-priority scan with a 90-second timeout. Repeat clicks use a private cache under `$XDG_RUNTIME_DIR/omarchy-hw-monitor`. After expiry, the next click shows the previous results while refreshing them. A running scan can finish after you close the card.

## Settings

To change the defaults, edit the existing widget entry in `bar.layout` in `~/.config/omarchy/shell.json`. Keep other entries intact.

```json
{
  "id": "io.github.a-polle.hw-monitor",
  "interval": 5,
  "cacheHours": 24,
  "diskPath": "/",
  "power": true,
  "heat": true,
  "cpu": true,
  "ram": true,
  "disk": true
}
```

Set any button to `false` to hide it. The bar interval accepts 1–300 seconds. Storage cache lifetime accepts 1–168 hours. A missing power profile or temperature sensor hides that button.

## Dependencies

- Omarchy with Quickshell, Linux procfs and sysfs, and Python 3 at `/usr/bin/python`. No pip packages or compilation are needed.
- Storage uses GNU `du` and `nice` from coreutils, `ionice` from util-linux and the session runtime directory.
- Power switching requires power-profiles-daemon with a readable state file and `powerprofilesctl`. Available profiles depend on hardware.
- The CPU dropdown uses readable cgroup v2 counters where available. It also works with process counters alone.

## Update or remove

```sh
omarchy plugin update io.github.a-polle.hw-monitor
```

Remove the plugin with this command.

```sh
omarchy plugin remove io.github.a-polle.hw-monitor
```

## Development

Run from the repository root.

```sh
python -B -m unittest -v
omarchy plugin validate "$PWD"
omarchy agent look plugin "$PWD"
```

## License

[MIT](LICENSE)
