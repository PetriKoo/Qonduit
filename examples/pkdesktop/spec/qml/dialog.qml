import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Dialog and prompt window (the PKDesktop module, Dialogs.java): a notice or a question (d.input) and buttons. The data comes from the module
// (host.data: colors, kind, text, input, initial, buttons, defaultId, cancelId and optionally title), the answer goes to the module as the event answer {button, value}. Enter = the default button, Esc = the cancel button.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    color: c.panel_bg
    readonly property var kindColors: ({ info: "#2F6FE4", question: "#2F6FE4", warning: "#E0A100", error: "#C62828" })
    readonly property var kindSymbols: ({ info: "i", question: "?", warning: "!", error: "×" })

    function choose(id) { host.send("answer", { button: id, value: d.input ? input.text : "" }) }

    Keys.onEscapePressed: choose(d.cancelId)
    Keys.onReturnPressed: if (!d.input) choose(d.defaultId)
    Keys.onEnterPressed: if (!d.input) choose(d.defaultId)
    focus: true

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 16

            Rectangle {
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: 40
                Layout.preferredHeight: 40
                radius: 20
                color: root.kindColors[d.kind] !== undefined ? root.kindColors[d.kind] : root.kindColors.info
                Text {
                    anchors.centerIn: parent
                    text: root.kindSymbols[d.kind] !== undefined ? root.kindSymbols[d.kind] : "i"
                    color: "white"
                    font.pixelSize: 24
                    font.bold: true
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10

                Text {   // title (in the host's own message and prompt windows; in the module's windows the title is in the window frame)
                    objectName: "title"
                    visible: d.title !== undefined && d.title !== ""
                    text: d.title !== undefined ? d.title : ""
                    color: c.panel_text
                    font.pixelSize: 16
                    font.bold: true
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                ScrollView {
                    id: scroll
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    TextArea {
                        objectName: "message"
                        text: d.text
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        color: c.panel_text
                        font.pixelSize: 14
                        padding: 2
                        background: Item { }
                    }
                }

                TextField {
                    id: input
                    objectName: "input"
                    visible: d.input
                    Layout.fillWidth: true
                    text: d.initial
                    selectByMouse: true
                    color: c.panel_text
                    selectionColor: c.accent
                    font.pixelSize: 14
                    leftPadding: 10
                    implicitHeight: 36
                    background: Rectangle { radius: 6; color: "white"; border.width: input.activeFocus ? 2 : 1; border.color: input.activeFocus ? c.accent : "#C9CCDA" }
                    onAccepted: root.choose(d.defaultId)
                    Component.onCompleted: if (d.input) { forceActiveFocus(); selectAll() }
                }
            }
        }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            Repeater {
                model: d.buttons
                delegate: Button {
                    id: button
                    required property var modelData
                    objectName: "btn:" + modelData.id
                    text: modelData.label
                    implicitHeight: 36
                    implicitWidth: Math.max(88, contentItem.implicitWidth + 28)
                    highlighted: modelData.id === d.defaultId
                    onClicked: root.choose(modelData.id)
                    Component.onCompleted: if (!d.input && modelData.id === d.defaultId) forceActiveFocus()
                    background: Rectangle {
                        radius: 6
                        color: button.highlighted ? (button.hovered ? c.accent_hover : c.accent) : (button.hovered ? "#E2E4EF" : "#ECEDF3")
                        border.color: button.activeFocus ? c.accent : "transparent"
                        border.width: 2
                    }
                    contentItem: Text {
                        text: button.text
                        color: button.highlighted ? "white" : c.panel_text
                        font.pixelSize: 14
                        font.bold: button.highlighted
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    Keys.onReturnPressed: clicked()
                    Keys.onEnterPressed: clicked()
                }
            }
        }
    }
}
