pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import Quickshell.Io
import qs.Commons
import qs.Ui

PopupCard {
  id: card
  property string metric: ""
  property var current: null
  contentWidth: fittedContentWidth(Style.space(370))
  contentHeight: fittedContentHeight(column.implicitHeight)

  function toggle(kind, button) {
    if (open && metric === kind) {
      owner.close()
      return
    }
    anchorItem = button
    metric = kind
    current = kind === "disk" ? disk : instant
    if (current === disk) {
      if (!disk.running) disk.startSample(kind)
    } else {
      instant.startSample(kind)
    }
    open = true
  }

  // Keep a disk scan alive when the user checks a second metric.
  component Sample: Process {
    id: sample
    property var rows: []
    property double timestamp: 0
    property string error: ""
    property string pending: ""

    function startSample(kind) {
      if (running) {
        pending = kind
        running = false
        return
      }
      rows = []
      error = ""
      command = ["/usr/bin/python", "-B", card.owner.helper, kind,
                 card.owner.diskPath, String(card.owner.cacheHours)]
      running = true
    }

    stdout: SplitParser {
      onRead: function(line) {
        try {
          const data = JSON.parse(line)
          if (data.error === "timeout") sample.error = "timeout"
          if (!Array.isArray(data.rows)) return
          sample.rows = data.rows.slice(0, 100).filter(row =>
            Array.isArray(row) && typeof row[0] === "string" &&
            typeof row[1] === "number" && isFinite(row[1]) && row[1] > 0)
          sample.timestamp = Number(data.time) || 0
        } catch (e) { sample.error = "failed" }
      }
    }
    onExited: function(code, status) {
      if (pending) {
        const kind = pending
        pending = ""
        Qt.callLater(startSample, kind)
      } else if (code || status) {
        error = "failed"
      }
    }
  }

  Item {
    Sample { id: instant }
    Sample { id: disk }
  }

  Flickable {
    id: list
    anchors.fill: parent
    contentWidth: width
    contentHeight: column.implicitHeight
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    flickableDirection: Flickable.VerticalFlick
    interactive: contentHeight > height

    Controls.ScrollBar.vertical: Controls.ScrollBar {
      id: scrollBar
      policy: Controls.ScrollBar.AsNeeded
    }

    WheelScroll { flickable: list }

    Snapshot {
      id: column
      width: list.width - (list.interactive ? scrollBar.width + Style.space(4) : 0)
      metric: card.metric
      rows: card.current ? card.current.rows : []
      busy: card.current ? card.current.running : false
      timestamp: card.current ? card.current.timestamp : 0
      error: card.current ? card.current.error : ""
      onShownChanged: if (shown === 5) list.contentY = 0
    }
  }
}
