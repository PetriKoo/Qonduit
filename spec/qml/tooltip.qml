import QtQuick

// Vihje (Qonduit-isäntä, ObjectDesktop::showTooltip): ikonin yli viipyvän hiiren kohdalle. Moduuli lähettää tämän `set_shell_qml`-viestillä (target tooltip, protokolla 13.6).
// host.data: text, colors (panel_bg, panel_text, field_border). Näkymän koko on juuriolion koko; isäntä sijoittaa sen hiiren alle ruudun sisään ja piilottaa sen, kun
// hiiri poistuu tai painetaan. Läpinäkyvä, ei ota hiirtä vastaan. Ilman tätä isäntä käyttää Qt:n omaa vihjettä.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    width: Math.min(360, label.implicitWidth + 20)
    height: label.implicitHeight + 12
    radius: 6
    color: c.panel_bg
    border.color: c.field_border
    border.width: 1

    Text {
        id: label
        objectName: "label"
        x: 10
        y: 6
        width: Math.min(340, implicitWidth)
        text: d.text
        color: c.panel_text
        font.pixelSize: 12
        wrapMode: Text.Wrap
    }
}
