import QtQuick

// The drag ghost (Qonduit host, IconWidget::startDrag): the icon's image and name follow the mouse above all windows; when dragging several objects
// the count in the corner. The module sends this with the `set_shell_qml` message (target dragghost, protocol 13.6). host.data: icon (data URL), name, count, colors (accent,
// desktop_text, panel_text), cellW, cellH, iconSize. Transparent, takes no mouse input; the host moves the view. Without this the host draws the ghost itself.
Item {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    opacity: 0.85

    Image {
        objectName: "image"
        x: (parent.width - width) / 2
        y: 8
        width: d.iconSize
        height: d.iconSize
        source: d.icon
        smooth: true
        sourceSize: Qt.size(d.iconSize * 2, d.iconSize * 2)
    }
    Text {
        objectName: "name"
        x: 4
        y: 8 + d.iconSize + 6
        width: parent.width - 8
        text: d.name
        color: c.desktop_text
        font.pixelSize: 12
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        elide: Text.ElideRight
        maximumLineCount: 2
    }
    Rectangle {   // the count, when dragging several
        objectName: "badge"
        visible: d.count > 1
        x: parent.width - 24
        y: 2
        width: 22
        height: 22
        radius: 11
        color: c.accent
        Text { anchors.centerIn: parent; text: d.count; color: "white"; font.pixelSize: 12; font.bold: true }
    }
}
