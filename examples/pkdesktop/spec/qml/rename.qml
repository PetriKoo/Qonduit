import QtQuick
import QtQuick.Controls

// Renaming an object at the icon (Qonduit host, ItemPane::beginRename). The module sends this with the `set_shell_qml` message (target rename,
// protocol 13.6). The host places the view over the icon's name (width at least 110 px, height 26 px) and gives host.data: colors, text (the current name),
// maxLength. Events to the host: commit {text} (Enter) and cancel (Esc). Losing the focus confirms the name (the host reads the field `field`).
// The host sends the module item_rename_request only if the name changed; the name changes only when the module confirms.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    color: c.field_bg_focus
    border.color: c.accent
    border.width: 1
    radius: 6

    TextField {
        id: field
        objectName: "field"
        anchors.fill: parent
        anchors.margins: 1
        text: d.text
        maximumLength: d.maxLength
        horizontalAlignment: TextInput.AlignHCenter
        verticalAlignment: TextInput.AlignVCenter
        color: c.desktop_text
        selectionColor: c.accent
        selectedTextColor: "#FFFFFF"
        font.pixelSize: 13
        background: null
        selectByMouse: true
        Component.onCompleted: { forceActiveFocus(); selectAll() }
        Keys.onReturnPressed: host.send("commit", { text: field.text })
        Keys.onEnterPressed: host.send("commit", { text: field.text })
        Keys.onEscapePressed: host.send("cancel")
    }
}
