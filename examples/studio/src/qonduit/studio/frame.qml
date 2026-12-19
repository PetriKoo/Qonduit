import QtQuick

// Studio's window frame: a slim title bar in the activity's color, the title in the middle, three small square buttons on the right.
// The host does the hard parts (resizing from the border, snapping, the window menu); this file only draws and reports what the user did.
//
//   data from the host   host.data.title, active, maximized, titleHeight, border, colors {frame_active, frame_active_text, frame_inactive, frame_inactive_text, accent}
//   events to the host   activate        a press on the bar
//                        move {dx, dy}   dragging the bar (the pointer stays on the bar while the window follows, so these are plain differences)
//                        moveEnd {x, y}  the drag ended (at a screen edge the window snaps: left/right half, top = maximize)
//                        minimize, maximize, close, menu {x, y}
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    readonly property color fg: d.active ? c.frame_active_text : c.frame_inactive_text
    color: d.active ? c.frame_active : c.frame_inactive

    // A colored strip along the top edge: you can see at a glance which window is in front
    Rectangle { x: 0; y: 0; width: parent.width; height: 3; color: d.active ? c.accent : "transparent" }

    Item {
        id: bar
        x: d.border
        y: d.border
        width: root.width - 2 * d.border
        height: d.titleHeight

        MouseArea {
            id: drag
            objectName: "titlebar"
            anchors.fill: parent
            property real px: 0
            property real py: 0
            property bool moved: false
            onPressed: function (m) { px = m.x; py = m.y; moved = false; host.send("activate") }
            onPositionChanged: function (m) { if (pressed) { moved = true; host.send("move", { dx: Math.round(m.x - px), dy: Math.round(m.y - py) }) } }
            onReleased: function (m) { if (moved) { const p = drag.mapToItem(root, m.x, m.y); host.send("moveEnd", { x: Math.round(p.x), y: Math.round(p.y) }) } }
            onDoubleClicked: host.send("maximize")
        }
        MouseArea {                               // right button: the host asks Java for the window menu
            objectName: "titlebar-menu"
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            function rightClick() { host.send("menu", { x: 10, y: height }) }
            onClicked: function (m) { host.send("activate"); const p = mapToItem(root, m.x, m.y); host.send("menu", { x: Math.round(p.x), y: Math.round(p.y) }) }
        }

        Text {
            objectName: "title"
            anchors.centerIn: parent
            width: parent.width - 150
            horizontalAlignment: Text.AlignHCenter
            text: d.title
            color: root.fg
            font.pixelSize: 13
            font.bold: d.active
            elide: Text.ElideRight
        }

        Row {
            anchors.right: parent.right
            anchors.rightMargin: 4
            anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            Repeater {
                model: [ { name: "minimize", glyph: "–" }, { name: "maximize", glyph: d.maximized ? "❐" : "□" }, { name: "close", glyph: "✕" } ]
                delegate: Rectangle {
                    required property var modelData
                    objectName: "btn:" + modelData.name
                    width: 26; height: 20; radius: 4
                    color: area.containsMouse ? (modelData.name === "close" ? "#E5484D" : Qt.rgba(root.fg.r, root.fg.g, root.fg.b, 0.2)) : "transparent"
                    function click() { host.send(modelData.name) }
                    Text { anchors.centerIn: parent; text: modelData.glyph; color: root.fg; font.pixelSize: 12 }
                    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: parent.click() }
                }
            }
        }
    }
}
