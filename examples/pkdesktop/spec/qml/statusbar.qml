import QtQuick

// A container window's status line (Qonduit host, ContainerView): the text set by the module from the object's `status` field (e.g. an order's summary "Products: 3   Total: 13.50 €").
// The module sends this with the `set_shell_qml` message (target statusbar, protocol 13.6). host.data: text, colors (panel_bg, panel_text, field_border, accent);
// the module's data can give `height` (px, default 26). The row is hidden when the text is empty. Without this the host uses a QLabel.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    color: c ? c.panel_bg : "transparent"

    Rectangle { width: parent.width; height: 1; color: c ? c.field_border : "transparent" }
    Text {
        objectName: "text"
        x: 10
        width: parent.width - 20
        anchors.verticalCenter: parent.verticalCenter
        text: d.text !== undefined ? d.text : ""
        color: c ? c.panel_text : "black"
        font.pixelSize: 13
        elide: Text.ElideRight
        Accessible.role: Accessible.StatusBar
        Accessible.name: text
    }
}
