import QtQuick
import QtQuick.Controls

// An MDI window's title bar (Qonduit host, WindowFrame.cpp). The module sends this with the `set_shell_qml` message (target windowframe, protocol 13.6);
// new windows get their frame from it (those already open keep theirs). The whole frame's surface (border and title bar) is this QML; the host places the window's content inside the borders and the title and handles resizing from the edges.
// host.data: colors (frame_active, frame_active_text, frame_inactive, frame_inactive_text, accent), texts (minimize, maximize, restore, close: the buttons' tooltips from the language pack), title, active, maximized; titleHeight and border (px; the module's data can
// give them: default 30 and 4), which the host uses in its layout.
// Events to the host: activate (press), move {dx, dy} (dragging the title), moveEnd {x, y} (in frame coordinates; the drag ended: at an edge the window snaps: left/right = half, top = maximize), minimize, maximize (also a double click), close, menu {x, y} (right button in the title bar; in frame coordinates).
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    readonly property color fg: d.active ? c.frame_active_text : c.frame_inactive_text
    color: d.active ? c.frame_active : c.frame_inactive

    component Glyph: Rectangle {
        id: g
        property string glyph: ""
        property bool danger: false
        property string tip: ""
        signal clicked()
        function click() { clicked() }   // the tests call click() like on a button
        height: Math.max(14, d.titleHeight - 8)   // the buttons scale with the title bar's height
        width: Math.round(height * 1.27)
        radius: Math.max(3, Math.round(height / 4.4))
        anchors.verticalCenter: parent.verticalCenter
        color: area.containsMouse ? (danger ? "#E5484D" : Qt.rgba(root.fg.r, root.fg.g, root.fg.b, 0.18)) : "transparent"
        Text { anchors.centerIn: parent; text: g.glyph; color: g.danger && area.containsMouse ? "white" : root.fg; font.pixelSize: Math.max(9, Math.round(g.height * 0.64)) }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: g.clicked() }
        ToolTip.visible: area.containsMouse && tip !== ""
        ToolTip.delay: 600
        ToolTip.text: tip
        Accessible.role: Accessible.Button
        Accessible.name: tip
    }

    // Title bar: the whole frame's surface is this QML (the border is the background color), the title bar is inside the border at the top and the window's content below it.
    // There are no mouse targets at the border, so the host gets the event and handles resizing.
    Item {
        id: bar
        x: d.border
        y: d.border
        width: root.width - 2 * d.border
        height: d.titleHeight

        // Dragging: the pointer stays over the title as the window moves along, so the movement is directly the offset
        MouseArea {
            id: drag
            objectName: "titlebar"
            anchors.fill: parent
            property real px: 0
            property real py: 0
            property bool moved: false
            function doubleClick() { host.send("maximize") }
            function release(x, y) { host.send("moveEnd", { x: x, y: y }) }   // tests
            onPressed: function (m) { px = m.x; py = m.y; moved = false; host.send("activate") }
            onPositionChanged: function (m) { if (pressed) { moved = true; host.send("move", { dx: Math.round(m.x - px), dy: Math.round(m.y - py) }) } }
            onReleased: function (m) { if (moved) { const p = drag.mapToItem(root, m.x, m.y); host.send("moveEnd", { x: Math.round(p.x), y: Math.round(p.y) }) } }   // dragging to an edge: the host snaps the window
            onDoubleClicked: host.send("maximize")
        }

        // Right button in the title bar: the window's menu (the host asks the module for the contents, protocol 14)
        MouseArea {
            objectName: "titlebar-menu"
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            function rightClick() { host.send("menu", { x: 10, y: height }) }   // tests
            onClicked: function (m) {
                host.send("activate")
                const p = mapToItem(root, m.x, m.y)
                host.send("menu", { x: Math.round(p.x), y: Math.round(p.y) })
            }
        }

        Text {
            objectName: "title"
            Accessible.role: Accessible.TitleBar
            Accessible.name: d.title
            anchors.verticalCenter: parent.verticalCenter
            x: 12
            width: parent.width - buttons.width - 28
            text: d.title
            color: root.fg
            font.pixelSize: Math.max(10, Math.round(d.titleHeight * 0.43))
            font.bold: d.active
            elide: Text.ElideRight
        }

        Row {
            id: buttons
            anchors.right: parent.right
            anchors.rightMargin: 6
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Glyph { objectName: "btn:minimize"; glyph: "–"; tip: d.texts ? d.texts.minimize : ""; onClicked: host.send("minimize") }
            Glyph { objectName: "btn:maximize"; glyph: d.maximized ? "❐" : "□"; tip: d.texts ? (d.maximized ? d.texts.restore : d.texts.maximize) : ""; onClicked: host.send("maximize") }
            Glyph { objectName: "btn:close"; glyph: "✕"; danger: true; tip: d.texts ? d.texts.close : ""; onClicked: host.send("close") }
        }
    }
}
