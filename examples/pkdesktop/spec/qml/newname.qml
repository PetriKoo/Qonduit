import QtQuick
import QtQuick.Controls

// The new object's name prompt (Qonduit host, ObjectDesktop::createWithPrompt). The module sends this with the `set_shell_qml` message (target newname,
// protocol 13.6). host.data: colors (panel_bg, panel_text, accent, accent_hover, field_border), title, label, ok, cancel, text (the initial value).
// The answer to the host: answer {button: "ok", value} or answer {button: "cancel"}. Enter = OK (when the name is not empty), Esc = cancel.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    readonly property bool valid: field.text.trim() !== ""
    color: c.panel_bg
    border.color: "#8B90A8"
    border.width: 1

    function accept() { if (valid) host.send("answer", { button: "ok", value: field.text.trim() }) }
    function cancel() { host.send("answer", { button: "cancel" }) }
    Keys.onEscapePressed: cancel()

    Text { objectName: "title"; x: 24; y: 20; text: d.title; color: c.panel_text; font.pixelSize: 18; font.bold: true }
    Text { objectName: "label"; x: 24; y: 58; text: d.label; color: c.panel_text; font.pixelSize: 14; opacity: 0.85 }
    TextField {
        id: field
        objectName: "field"
        x: 24
        y: 82
        width: parent.width - 48
        height: 38
        text: d.text
        maximumLength: 128
        color: c.panel_text
        selectByMouse: true
        font.pixelSize: 14
        background: Rectangle { radius: 6; color: "transparent"; border.width: field.activeFocus ? 2 : 1; border.color: field.activeFocus ? c.accent : c.field_border }
        Component.onCompleted: forceActiveFocus()
        Keys.onReturnPressed: root.accept()
        Keys.onEnterPressed: root.accept()
        Keys.onEscapePressed: root.cancel()
    }

    Row {
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 20
        spacing: 10
        Button {
            id: okButton
            objectName: "btn:ok"
            text: d.ok
            width: 96
            height: 38
            enabled: root.valid
            onClicked: root.accept()
            background: Rectangle { radius: 6; opacity: okButton.enabled ? 1 : 0.4; color: okButton.hovered ? c.accent_hover : c.accent }
            contentItem: Text { text: okButton.text; color: "white"; font.pixelSize: 14; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        }
        Button {
            id: cancelButton
            objectName: "btn:cancel"
            text: d.cancel
            width: 96
            height: 38
            onClicked: root.cancel()
            background: Rectangle { radius: 6; color: cancelButton.hovered ? "#00000018" : "transparent"; border.width: 1; border.color: c.field_border }
            contentItem: Text { text: cancelButton.text; color: c.panel_text; font.pixelSize: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        }
    }
}
