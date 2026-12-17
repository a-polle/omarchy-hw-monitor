pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.a-polle.hw-monitor"
  implicitWidth: grid.implicitWidth
  implicitHeight: grid.implicitHeight

  readonly property string helper: decodeURIComponent(Qt.resolvedUrl("monitor.py").toString().slice(7))
  readonly property string diskPath: {
    const path = String(setting("diskPath", "/"))
    return path.startsWith("/") ? path : "/"
  }
  readonly property int cacheHours: limit("cacheHours", 24, 168)
  readonly property int interval: limit("interval", 5, 300)
  readonly property var metrics: ["power", "heat", "cpu", "ram", "disk"].filter(k => setting(k, true))
  property var stats: ({})

  function limit(key, fallback, max) {
    const n = Number(setting(key, fallback))
    return isFinite(n) ? Math.max(1, Math.min(max, Math.round(n))) : fallback
  }

  function close() { ranking.open = false }

  function gigabytes(value) {
    const g = value / 1073741824
    return g >= 1024 ? Commons.I18n.formatNumber(g / 1024, 1) + "T"
                     : Commons.I18n.formatNumber(g, g < 10 ? 1 : 0) + "G"
  }

  function label(key) {
    const n = stats[key]
    if (n == null) return ""
    if (key === "power") return strings.t(n)
    if (key === "heat") return Commons.I18n.formatNumber(n, 0) + "°C"
    if (key === "cpu") return Commons.I18n.formatNumber(n) + "%"
    return gigabytes(n)
  }

  function tip(key) {
    const n = stats[key]
    if (n == null) return ""
    if (key === "power") return strings.t("power")
    if (key === "heat" || key === "cpu") return strings.t(key + "Tip").arg(Commons.I18n.formatNumber(n, 0))
    return strings.t(key + "Tip").arg(gigabytes(n)).arg(gigabytes(key === "ram" ? stats.total : stats.size))
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // Restart with fresh settings when the bar layout changes.
  readonly property var readerArgs: ["/usr/bin/python", "-B", helper, "watch", String(interval), metrics.join(","), diskPath]
  function restartReader() {
    restart.interval = 100
    restart.restart()
  }
  onReaderArgsChanged: restartReader()
  Component.onCompleted: restart.restart()

  Timer {
    id: restart
    interval: 100
    onTriggered: {
      if (watcher.running) {
        watcher.reloading = true
        watcher.running = false
      }
      else if (root.metrics.length) {
        watcher.command = root.readerArgs
        watcher.running = true
      }
    }
  }
  Process {
    id: watcher
    property bool reloading: false
    stdout: SplitParser {
      onRead: function(line) {
        try { root.stats = JSON.parse(line) } catch (e) {}
      }
    }
    onExited: function(code, status) {
      restart.interval = reloading ? 100 : 5000
      reloading = false
      restart.restart()
    }
  }

  Process {
    id: cycle
    onExited: root.restartReader()
  }

  Grid {
    id: grid
    columns: root.vertical ? 1 : 5
    spacing: Style.space(2)
    Repeater {
      model: root.metrics
      delegate: WidgetButton {
        id: button
        required property string modelData
        readonly property string key: modelData
        readonly property string glyph: ({power: "󰓅", heat: "󰈐", cpu: "󰻠", ram: "󰍛", disk: "󰋊"})[key]
        bar: root.bar
        text: root.stats[key] == null ? "" : glyph + (root.vertical ? "" : " " + root.label(key))
        tooltipText: root.tip(key)
        active: (key === "heat" && root.stats.heat >= 85) ||
                (key === "cpu" && root.stats.cpu >= 90) ||
                (key === "ram" && root.stats.ram >= 0.9 * root.stats.total) ||
                (key === "disk" && root.stats.disk < 0.1 * root.stats.size)
        onPressed: function(mouseButton) {
          if (mouseButton !== Qt.LeftButton) return
          if (key === "power") {
            if (cycle.running) return
            const next = {"power-saver": "balanced", balanced: "performance", performance: "power-saver"}
            cycle.command = ["powerprofilesctl", "set", next[root.stats.power]]
            cycle.running = true
          } else {
            ranking.toggle(key, button)
          }
        }
      }
    }
  }

  Ranking {
    id: ranking
    anchorItem: root
    bar: root.bar
    owner: root
  }
}
