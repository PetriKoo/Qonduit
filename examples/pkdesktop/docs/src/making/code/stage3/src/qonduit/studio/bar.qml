import QtQuick
import QtQuick.Layouts

// Studio's bar. It replaces the host's taskbar completely; the host only feeds it data and relays its events.
//
//   data from the host   host.data.tasks      [{id, title, active, urgent}]  the windows (the host keeps tasksNonce up to date)
//   data from Java       host.data.bar        {bg, text, muted, accent}      colors
//                        host.data.activities [{name, color, count, current}] the activities (stage 3)
//                        host.data.locale, timeFormat, dateFormat            how the clock is written
//   events to the host   task {id}            a window button was clicked (the host activates / minimizes / restores it)
//                        taskMenu {id,x,y}    right click on a window button (the host shows its window menu)
//   events to Java       palette              the launcher button was clicked  (the host does not know it, so it forwards it)
//                        activity {index}, addActivity, renameActivity {index}, removeActivity   (stage 3)
Item {
    id: root
    readonly property var d: host.data
    readonly property var bar: d.bar !== undefined ? d.bar : ({ bg: "#14121C", text: "#F3F0FF", muted: "#9A94B8", accent: "#8B5CF6" })
    property var tasks: []
    property int tasksNonce: -1
    property date now: new Date()

    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }   // QML keeps the time, Java only says how to write it

    // The host raises tasksNonce when the list of windows changes; rebuilding the buttons only then keeps the clock tick cheap.
    function sync() { if (d.tasksNonce !== tasksNonce) { tasksNonce = d.tasksNonce; tasks = d.tasks } }
    Connections { target: host; function onDataChanged() { root.sync() } }
    Component.onCompleted: sync()

    Rectangle { anchors.fill: parent; color: root.bar.bg }
    Rectangle { anchors.top: parent.top; width: parent.width; height: 2; color: root.bar.accent }   // a thin accent line: the desktop's signature

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 14
        anchors.topMargin: 2
        spacing: 8

        // The launcher button (stage 4 opens the palette from it)
        Rectangle {
            objectName: "brand"
            Layout.preferredHeight: 28
            Layout.preferredWidth: brandRow.implicitWidth + 24
            radius: 14
            color: root.bar.accent
            function click() { host.send("palette") }
            Row {
                id: brandRow
                anchors.centerIn: parent
                spacing: 7
                Text { id: brandText; text: "Studio"; color: "white"; font.pixelSize: 13; font.bold: true; anchors.verticalCenter: parent.verticalCenter }
                // A magnifier drawn with two shapes: no font has to contain a search glyph
                Item {
                    width: 12; height: 12
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle { x: 0; y: 0; width: 9; height: 9; radius: 4.5; color: "transparent"; border.color: "white"; border.width: 1.6 }
                    Rectangle { x: 7.2; y: 8.2; width: 5; height: 1.8; radius: 0.9; color: "white"; rotation: 45; transformOrigin: Item.Left }
                }
            }
            MouseArea { anchors.fill: parent; onClicked: parent.click() }
        }

        // The activities: a colored dot, the name, how many windows it holds. The current one is highlighted.
        Repeater {
            model: d.activities ? d.activities : []
            delegate: Rectangle {
                required property var modelData
                required property int index
                objectName: "act:" + index
                property string text: modelData.name
                property int count: modelData.count
                property bool current: modelData.current
                Layout.preferredHeight: 28
                Layout.preferredWidth: actLabel.implicitWidth + 40
                radius: 14
                color: modelData.current ? Qt.rgba(1, 1, 1, 0.14) : "transparent"
                border.width: modelData.current ? 1 : 0
                border.color: modelData.color
                function click() { host.send("activity", { index: index }) }
                function rightClick() { host.send("renameActivity", { index: index }) }
                Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: modelData.color }
                Text {
                    id: actLabel
                    x: 24
                    anchors.verticalCenter: parent.verticalCenter
                    text: modelData.name + (modelData.count > 0 ? "  " + modelData.count : "")
                    color: modelData.current ? root.bar.text : root.bar.muted
                    font.pixelSize: 13
                    font.bold: modelData.current
                }
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: function (m) { if (m.button === Qt.RightButton) parent.rightClick(); else parent.click() }
                }
            }
        }
        Rectangle {    // "+": a new activity (a right click removes the last one when it is empty)
            objectName: "addact"
            Layout.preferredHeight: 28
            Layout.preferredWidth: 28
            radius: 14
            color: "transparent"
            border.width: 1
            border.color: root.bar.muted
            function click() { host.send("addActivity") }
            function rightClick() { host.send("removeActivity") }
            Text { anchors.centerIn: parent; text: "+"; color: root.bar.muted; font.pixelSize: 16 }
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: function (m) { if (m.button === Qt.RightButton) parent.rightClick(); else parent.click() }
            }
        }

        Rectangle { Layout.preferredWidth: 1; Layout.preferredHeight: 20; color: root.bar.muted; opacity: 0.4 }

        // One button per window (only the windows of the current activity: the host hides the others)
        Repeater {
            model: root.tasks
            delegate: Rectangle {
                required property var modelData
                objectName: "task:" + modelData.id
                property string text: modelData.title
                Layout.preferredHeight: 28
                Layout.preferredWidth: Math.min(180, Math.max(80, label.implicitWidth + 24))
                radius: 8
                color: modelData.active ? Qt.rgba(1, 1, 1, 0.16) : "transparent"
                border.width: modelData.urgent ? 1 : 0
                border.color: root.bar.accent
                function click() { host.send("task", { id: modelData.id }) }
                function rightClick() {
                    const p = mapToItem(null, 0, height)
                    host.send("taskMenu", { id: modelData.id, x: Math.round(p.x), y: Math.round(p.y) })
                }
                Text {
                    id: label
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    verticalAlignment: Text.AlignVCenter
                    text: modelData.title
                    color: modelData.active ? root.bar.text : root.bar.muted
                    font.pixelSize: 13
                    elide: Text.ElideRight
                }
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: function (m) { if (m.button === Qt.RightButton) parent.rightClick(); else parent.click() }
                }
            }
        }

        Item { Layout.fillWidth: true }

        Text {
            objectName: "clock"
            text: d.timeFormat ? root.now.toLocaleTimeString(Qt.locale(d.locale), d.timeFormat) + "   " + root.now.toLocaleDateString(Qt.locale(d.locale), d.dateFormat) : ""
            color: root.bar.text
            font.pixelSize: 13
            Layout.alignment: Qt.AlignVCenter
        }
    }
}
