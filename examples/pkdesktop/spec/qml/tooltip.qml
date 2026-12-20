import QtQuick

// Tooltip (Qonduit host, ObjectDesktop::showTooltip): at the mouse lingering over an icon. The module sends this with the `set_shell_qml` message (target tooltip, protocol 13.6).
// host.data: text, colors (panel_bg, panel_text, field_border). The view's size is the root object's size; the host places it under the mouse inside the screen and hides it when
// the mouse leaves or is pressed. Transparent, takes no mouse input. Without this the host uses Qt's own tooltip.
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
