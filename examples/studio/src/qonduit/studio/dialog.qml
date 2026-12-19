import QtQuick
import QtQuick.Layouts

// Studio's questions and message boxes (host.prompt, host.messageBox). Without this the host falls back to Qt's own plain dialogs.
//
//   data from the host   host.data.title, text, kind (info, question, warning, error), input (true for a text question), initial,
//                        buttons [{id, label}], defaultId, cancelId
//   data from Java       host.data.look   {bg, text, muted, accent}   the colors of the current activity (Look.bar)
//   events to the host   answer {button, value}   Enter = the default button, Escape = the cancel button
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var look: d.look ? d.look : ({ bg: "#1A1726", text: "#F3F0FF", muted: "#9A94B8", accent: "#8B5CF6" })
    readonly property var kindColors: ({ warning: "#FBBF24", error: "#FB7185" })
    readonly property color mark: kindColors[d.kind] !== undefined ? kindColors[d.kind] : look.accent

    color: look.bg
    border.width: 1
    border.color: Qt.tint(look.bg, Qt.rgba(1, 1, 1, 0.12))   // opaque: a translucent border would show the window's light clear color
    focus: true

    function choose(id) { host.send("answer", { button: id, value: d.input ? input.text : "" }) }

    Keys.onEscapePressed: choose(d.cancelId)
    Keys.onReturnPressed: choose(d.defaultId)
    Keys.onEnterPressed: choose(d.defaultId)

    Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top } height: 3; color: root.mark }   // the activity's color, like the frames

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 22
        anchors.topMargin: 24
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Rectangle {   // a dot of the activity's color; warnings and errors get their own
                Layout.alignment: Qt.AlignVCenter
                width: 10; height: 10; radius: 5
                color: root.mark
            }
            Text {
                objectName: "title"
                Layout.fillWidth: true
                text: d.title !== undefined ? d.title : ""
                color: root.look.text
                font.pixelSize: 17
                font.bold: true
                elide: Text.ElideRight
            }
        }

        Text {
            objectName: "message"
            Layout.fillWidth: true
            Layout.fillHeight: !d.input
            text: d.text !== undefined ? d.text : ""
            visible: text !== ""
            color: root.look.muted
            font.pixelSize: 14
            wrapMode: Text.Wrap
            elide: Text.ElideRight
        }

        Rectangle {   // the text field of a question
            id: field
            visible: d.input === true
            Layout.fillWidth: true
            Layout.preferredHeight: 38
            radius: 10
            color: Qt.rgba(1, 1, 1, 0.06)
            border.width: input.activeFocus ? 2 : 1
            border.color: input.activeFocus ? root.look.accent : Qt.rgba(1, 1, 1, 0.14)
            TextInput {
                id: input
                objectName: "input"
                anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                verticalAlignment: TextInput.AlignVCenter
                text: d.initial !== undefined ? d.initial : ""
                color: root.look.text
                selectionColor: root.look.accent
                selectedTextColor: "white"
                font.pixelSize: 15
                clip: true
                selectByMouse: true
                Keys.onEscapePressed: root.choose(d.cancelId)
                onAccepted: root.choose(d.defaultId)
                Component.onCompleted: if (d.input) { forceActiveFocus(); selectAll() }
            }
        }

        Item { Layout.fillHeight: true; visible: d.input === true }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            Repeater {
                model: d.buttons ? d.buttons : []
                delegate: Rectangle {
                    id: button
                    required property var modelData
                    readonly property bool primary: modelData.id === root.d.defaultId
                    objectName: "btn:" + modelData.id
                    function click() { root.choose(modelData.id) }
                    implicitHeight: 32
                    implicitWidth: Math.max(84, label.implicitWidth + 32)
                    radius: 16
                    color: primary ? (area.containsMouse ? Qt.lighter(root.look.accent, 1.15) : root.look.accent)
                                   : (area.containsMouse ? Qt.rgba(1, 1, 1, 0.12) : Qt.rgba(1, 1, 1, 0.05))
                    border.width: primary ? 0 : 1
                    border.color: Qt.rgba(1, 1, 1, 0.16)
                    Text {
                        id: label
                        anchors.centerIn: parent
                        text: button.modelData.label
                        color: button.primary ? "white" : root.look.text
                        font.pixelSize: 14
                        font.bold: button.primary
                    }
                    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: button.click() }
                }
            }
        }
    }
}
