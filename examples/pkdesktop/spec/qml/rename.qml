import QtQuick
import QtQuick.Controls

// Olion nimen muokkaus ikonin kohdalla (Qonduit-isäntä, ItemPane::beginRename). Moduuli lähettää tämän `set_shell_qml`-viestillä (target rename,
// protokolla 13.6). Isäntä asettaa näkymän ikonin nimen päälle (leveys vähintään 110 px, korkeus 26 px) ja antaa host.data: colors, text (nykyinen nimi),
// maxLength. Tapahtumat isännälle: commit {text} (Enter) ja cancel (Esc). Kohdistuksen menetys vahvistaa nimen (isäntä lukee kentän `field`).
// Isäntä lähettää moduulille item_rename_request vain, jos nimi muuttui; nimi vaihtuu vasta moduulin vahvistaessa.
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
