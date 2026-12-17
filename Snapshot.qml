pragma ComponentBehavior: Bound
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
  id: card
  required property string metric
  required property var rows
  property bool busy: false
  property string error: ""
  property double timestamp: 0
  property int shown: 5
  onRowsChanged: shown = 5
  onMetricChanged: shown = 5

  // Omarchy exposes these theme groups as dynamic Qt objects.
  readonly property var fonts: Style.font
  readonly property var paletteGroup: Commons.Color.popups

  function format(value) {
    if (metric === "cpu") return Commons.I18n.formatNumber(value, 1) + "%"
    if (metric === "heat") return Commons.I18n.formatNumber(value, 0) + "°C"
    if (value >= 1073741824) return Commons.I18n.formatNumber(value / 1073741824, 1) + " GiB"
    return Commons.I18n.formatNumber(value / 1048576, 0) + " MiB"
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: card.paletteGroup.text
    font.family: card.fonts.family
    font.pixelSize: card.fonts.body
    elide: Text.ElideRight
    maximumLineCount: 1
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  spacing: Style.space(8)
  Label {
    text: card.metric ? strings.t(card.metric) : ""
    font.bold: true
    font.pixelSize: card.fonts.subtitle
  }
  Repeater {
    model: card.rows.slice(0, card.shown)
    delegate: Item {
      id: rowItem
      required property var modelData
      width: card.width
      height: amount.implicitHeight + Style.space(6)
      Rectangle {
        height: parent.height
        width: parent.width * Math.min(1, rowItem.modelData[1] / Math.max(1e-9, card.rows[0]?.[1] || 0))
        color: card.paletteGroup.text
        opacity: 0.09
        radius: Style.space(3)
      }
      Label {
        anchors.verticalCenter: parent.verticalCenter
        x: Style.space(5)
        width: parent.width - amount.width - Style.space(18)
        text: String(rowItem.modelData[0]).replace(/[\u0000-\u001f\u007f-\u009f\u2066-\u2069\u202a-\u202e]/g, " ")
      }
      Label {
        id: amount
        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        anchors.rightMargin: Style.space(5)
        text: card.format(rowItem.modelData[1])
      }
    }
  }
  Button {
    visible: !card.busy && card.rows.length > card.shown
    text: strings.t("more")
    foreground: card.paletteGroup.text
    bordered: true
    onClicked: card.shown += 5
  }
  Label {
    width: parent.width
    opacity: 0.75
    visible: text !== ""
    text: card.busy ? strings.t(card.metric === "disk" ? "scanning" : "loading")
      : card.error ? strings.t(card.error)
      : !card.rows.length ? strings.t("empty")
      : card.metric === "disk" ? strings.t("diskNote").arg(Qt.formatDateTime(new Date(card.timestamp * 1000), Qt.locale(Commons.I18n.formatLocale), Locale.ShortFormat))
      : card.metric === "ram" ? ""
      : strings.t(card.metric + "Note")
  }

}
