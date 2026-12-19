import QtQuick

// The palette: a search box and a list of results over a dark veil.
//
//   data from Java   host.data.colors    {bg, text, muted, accent}
//                    host.data.results   [{kind, title, subtitle, pinnable}]   (host.data.nonce grows each time the list is replaced)
//   events to Java   query "text"        the text changed
//                    run index           Enter or a click on a result
//                    pin index           the pin button of a program
//                    close               Escape or a click outside the box
Item {
    id: root
    readonly property var d: host.data
    property var results: []
    property int selected: 0
    property int nonce: -1

    function sync() {
        if (d.nonce !== nonce) { nonce = d.nonce; results = d.results ? d.results : []; selected = 0 }
    }
    Connections { target: host; function onDataChanged() { root.sync() } }
    Component.onCompleted: { sync(); query.forceActiveFocus() }

    MouseArea { anchors.fill: parent; onClicked: host.send("close") }           // a click on the veil closes the palette

    Rectangle {
        id: box
        width: Math.min(640, root.width - 40)
        height: 74 + Math.min(root.results.length, 9) * 52 + 16
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.height * 0.18
        radius: 18
        color: root.d.colors ? root.d.colors.bg : "#14121C"
        border.width: 1
        border.color: root.d.colors ? root.d.colors.accent : "#8B5CF6"
        MouseArea { anchors.fill: parent }                                      // swallow clicks inside the box

        TextInput {
            id: query
            objectName: "query"
            x: 24
            y: 20
            width: parent.width - 48
            height: 34
            font.pixelSize: 22
            color: root.d.colors ? root.d.colors.text : "white"
            selectionColor: root.d.colors ? root.d.colors.accent : "#8B5CF6"
            clip: true
            focus: true
            onTextChanged: host.send("query", text)
            Keys.onPressed: function (e) {
                if (e.key === Qt.Key_Escape) { host.send("close"); e.accepted = true }
                else if (e.key === Qt.Key_Down) { root.selected = Math.min(root.results.length - 1, root.selected + 1); e.accepted = true }
                else if (e.key === Qt.Key_Up) { root.selected = Math.max(0, root.selected - 1); e.accepted = true }
                else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (root.results.length > 0) host.send("run", root.selected); e.accepted = true }
            }
            Text {
                visible: query.text === ""
                text: "Type to find a window, a program or a command"
                color: root.d.colors ? root.d.colors.muted : "#9A94B8"
                font.pixelSize: 22
            }
        }
        Rectangle { x: 20; y: 66; width: parent.width - 40; height: 1; color: root.d.colors ? root.d.colors.muted : "#9A94B8"; opacity: 0.35 }

        Column {
            x: 12
            y: 74
            width: parent.width - 24
            Repeater {
                model: root.results
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    objectName: "result:" + index
                    property string text: modelData.title
                    property string kind: modelData.kind
                    property bool current: index === root.selected
                    width: parent.width
                    height: 52
                    radius: 12
                    color: current ? Qt.rgba(1, 1, 1, 0.10) : "transparent"
                    function click() { host.send("run", index) }
                    function pin() { host.send("pin", index) }
                    Rectangle {                        // the kind of result as a colored badge
                        x: 12; anchors.verticalCenter: parent.verticalCenter
                        width: 62; height: 22; radius: 11
                        color: modelData.kind === "window" ? "#22D3EE" : modelData.kind === "app" ? "#8B5CF6" : "#FBBF24"
                        opacity: 0.85
                        Text { anchors.centerIn: parent; text: modelData.kind; color: "#10101A"; font.pixelSize: 11; font.bold: true }
                    }
                    Column {
                        x: 88; anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - 88 - (modelData.pinnable ? 64 : 12)
                        Text { text: modelData.title; color: root.d.colors ? root.d.colors.text : "white"; font.pixelSize: 16; elide: Text.ElideRight; width: parent.width }
                        Text { text: modelData.subtitle; color: root.d.colors ? root.d.colors.muted : "#9A94B8"; font.pixelSize: 12; elide: Text.ElideRight; width: parent.width }
                    }
                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.selected = index
                        onClicked: parent.click()
                    }
                    Rectangle {                        // pin button: puts a program on the desktop (stage 5)
                        visible: modelData.pinnable
                        objectName: "pin:" + index
                        anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        width: 44; height: 24; radius: 12
                        color: "transparent"; border.width: 1; border.color: root.d.colors ? root.d.colors.muted : "#9A94B8"
                        function click() { host.send("pin", index) }
                        Text { anchors.centerIn: parent; text: "pin"; color: root.d.colors ? root.d.colors.muted : "#9A94B8"; font.pixelSize: 11 }
                        MouseArea { anchors.fill: parent; onClicked: parent.click() }
                    }
                }
            }
        }
    }
}
