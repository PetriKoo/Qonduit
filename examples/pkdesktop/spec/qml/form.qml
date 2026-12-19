import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Olion kenttälomake (PKDesktop-moduuli, FormUi.java). Kaikki tieto tulee moduulilta (host.data), tapahtumat menevät moduulille:
//   edit {key, value}   kentän arvo muuttui (viiveellä ja kohdistuksen poistuessa)
//   add {name, value}   uusi kenttä              rename {key, name}   kentän nimeäminen uudelleen
//   delete {key}        kentän poisto            undo {}              viimeisimmän poiston kumoaminen
// Ominaisuudet: vieritys, Tab-siirtymä, Enter siirtää seuraavaan kenttään, kumoa/tee uudelleen (Ctrl+Z, Ctrl+Shift+Z), kopioi/liitä-valikko,
// kentän lajin mukainen muokkain ja tarkistus (luku, monirivinen, kuvan esikatselu), kentän nimeäminen suoraan paikan päällä,
// poiston kumoaminen ja "Tallennettu"-ilmaisin. Ulkoasun värit tulevat teemasta (spec/theme.xml), tekstit tiedostosta spec/screens.xml.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    readonly property var t: d.texts
    color: c.panel_bg
    property string renaming: ""
    property bool undoShown: false

    // Moduuli päivittää tilan: kenttälista (rakenne) vaihtui -> nimeämistila pois; poiston kumoaminen näkyviin
    property int structureNonce: d.structureNonce
    onStructureNonceChanged: renaming = ""
    property int undoNonce: d.undoNonce
    onUndoNonceChanged: { undoShown = d.undo !== null && d.undo !== undefined && d.undo.key !== ""; undoTimer.restart() }
    property int savedNonce: d.savedNonce
    onSavedNonceChanged: { savedLabel.opacity = 1; savedTimer.restart() }

    function formatted(template, field) { return template.replace("{field}", field) }

    Timer { id: undoTimer; interval: 10000; onTriggered: root.undoShown = false }
    Timer { id: savedTimer; interval: 1500; onTriggered: savedLabel.opacity = 0 }
    Shortcut { sequence: "Ctrl+N"; onActivated: addName.forceActiveFocus() }

    // Yhteinen tekstikenttä: reunus, kopioi/liitä-valikko ja Enter-käsittely
    component Edit: TextField {
        id: edit
        property bool invalid: false
        selectByMouse: true
        color: c.panel_text
        selectionColor: c.accent
        selectedTextColor: "white"
        placeholderTextColor: "#8A90A8"
        font.pixelSize: 14
        leftPadding: 10
        rightPadding: 10
        implicitHeight: 36
        background: Rectangle {
            radius: 6
            color: edit.enabled ? "white" : "#ECEDF3"
            border.width: edit.activeFocus ? 2 : 1
            border.color: edit.invalid ? "#C62828" : (edit.activeFocus ? c.accent : "#C9CCDA")
        }
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onClicked: menu.popup()
        }
        Menu {
            id: menu
            MenuItem { text: t.cut; enabled: edit.selectedText !== "" && !edit.readOnly; onTriggered: edit.cut() }
            MenuItem { text: t.copy; enabled: edit.selectedText !== ""; onTriggered: edit.copy() }
            MenuItem { text: t.paste; enabled: edit.canPaste && !edit.readOnly; onTriggered: edit.paste() }
            MenuItem { text: t.select_all; onTriggered: edit.selectAll() }
        }
    }

    component IconButton: ToolButton {
        id: button
        property string tip: ""
        implicitWidth: 28
        implicitHeight: 28
        hoverEnabled: true
        ToolTip.visible: hovered && tip !== ""
        ToolTip.delay: 400
        ToolTip.text: tip
        contentItem: Text {
            text: button.text
            color: button.enabled ? c.panel_text : "#B5B8C8"
            font.pixelSize: 15
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle { radius: 6; color: button.hovered && button.enabled ? "#E2E4EF" : "transparent" }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: d.heading
                color: c.panel_text
                font.pixelSize: 18
                font.bold: true
                elide: Text.ElideRight
            }
            Text {
                id: savedLabel
                objectName: "saved"
                text: "✓ " + t.saved
                color: "#2E7D32"
                font.pixelSize: 13
                opacity: 0
                Behavior on opacity { NumberAnimation { duration: 400 } }
            }
        }

        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth

            Column {
                width: scroll.availableWidth - 4
                spacing: 12

                Repeater {
                    model: d.fields
                    delegate: Item {
                        id: row
                        required property var modelData
                        readonly property string key: modelData.key
                        readonly property string kind: modelData.kind
                        readonly property string err: d.errors[key] !== undefined ? d.errors[key] : ""
                        width: parent.width
                        implicitHeight: col.implicitHeight

                        Timer {
                            id: debounce
                            interval: 150
                            onTriggered: row.flush()
                        }
                        property var editor: kind === "multiline" ? area : field
                        function flush() {
                            debounce.stop()
                            host.send("edit", { key: key, value: editor.text })
                        }
                        Component.onCompleted: if (key === d.focusKey) editor.forceActiveFocus()

                        Column {
                            id: col
                            width: parent.width
                            spacing: 4

                            RowLayout {
                                width: parent.width
                                spacing: 4
                                Text {
                                    Layout.fillWidth: true
                                    visible: root.renaming !== row.key
                                    text: row.key
                                    color: c.panel_text
                                    font.pixelSize: 13
                                    font.weight: Font.Medium
                                    elide: Text.ElideRight
                                    TapHandler { onDoubleTapped: if (!modelData.fixed) root.renaming = row.key }
                                }
                                Edit {
                                    id: renameEdit
                                    objectName: root.renaming === row.key ? "rname" : ""   // vain yksi nimeämiskenttä kerrallaan
                                    Layout.fillWidth: true
                                    visible: root.renaming === row.key
                                    placeholderText: t.rename_placeholder
                                    invalid: d.renameError.key === row.key
                                    onVisibleChanged: if (visible) { text = row.key; selectAll(); forceActiveFocus() }
                                    onAccepted: host.send("rename", { key: row.key, name: text })
                                    Keys.onEscapePressed: root.renaming = ""
                                }
                                IconButton {
                                    objectName: "rn:" + row.key
                                    text: "✎"
                                    enabled: !modelData.fixed
                                    tip: modelData.fixed ? t.fixed_tip : t.rename_tip
                                    onClicked: root.renaming = row.key
                                }
                                IconButton {
                                    objectName: "del:" + row.key
                                    text: "✕"
                                    enabled: !modelData.fixed
                                    tip: modelData.fixed ? t.fixed_tip : t.delete_tip
                                    onClicked: host.send("delete", { key: row.key })
                                }
                            }

                            Text {
                                objectName: d.renameError.key === row.key ? "renameError" : ""
                                visible: d.renameError.key === row.key && root.renaming === row.key
                                width: parent.width
                                text: d.renameError.message
                                color: "#C62828"
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }

                            RowLayout {
                                width: parent.width
                                spacing: 10
                                Rectangle {   // kuvakentän esikatselu
                                    visible: row.kind === "image"
                                    Layout.preferredWidth: 56
                                    Layout.preferredHeight: 56
                                    radius: 6
                                    color: "#E7E9F2"
                                    border.color: "#C9CCDA"
                                    Image {
                                        objectName: row.kind === "image" ? "preview" : ""   // vain kuvakentän esikatselu on nimetty
                                        anchors.fill: parent
                                        anchors.margins: 3
                                        source: d.previews[row.key] !== undefined ? d.previews[row.key] : ""
                                        fillMode: Image.PreserveAspectFit
                                        smooth: true
                                    }
                                }
                                Edit {
                                    id: field
                                    objectName: row.kind !== "multiline" ? "v:" + row.key : ""
                                    visible: row.kind !== "multiline"
                                    Layout.fillWidth: true
                                    text: modelData.value
                                    invalid: row.err !== ""
                                    inputMethodHints: row.kind === "number" ? Qt.ImhFormattedNumbersOnly : Qt.ImhNone
                                    Accessible.name: row.key
                                    onTextEdited: debounce.restart()
                                    onEditingFinished: if (debounce.running) row.flush()
                                    onAccepted: { row.flush(); nextItemInFocusChain().forceActiveFocus() }
                                }
                                ScrollView {
                                    visible: row.kind === "multiline"
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 84
                                    TextArea {
                                        id: area
                                        objectName: row.kind === "multiline" ? "v:" + row.key : ""
                                        text: modelData.value
                                        selectByMouse: true
                                        wrapMode: TextEdit.Wrap
                                        color: c.panel_text
                                        font.pixelSize: 14
                                        Accessible.name: row.key
                                        background: Rectangle { radius: 6; color: "white"; border.width: area.activeFocus ? 2 : 1; border.color: area.activeFocus ? c.accent : "#C9CCDA" }
                                        onTextChanged: if (activeFocus) debounce.restart()
                                        onActiveFocusChanged: if (!activeFocus && debounce.running) row.flush()
                                    }
                                }
                            }

                            Text {
                                visible: row.err !== ""
                                objectName: "err:" + row.key
                                width: parent.width
                                text: row.err
                                color: "#C62828"
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }
                        }
                    }
                }
            }
        }

        // Poiston kumoaminen
        Rectangle {
            Layout.fillWidth: true
            visible: root.undoShown
            implicitHeight: 40
            radius: 8
            color: "#323646"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 6
                Text {
                    Layout.fillWidth: true
                    objectName: "undoText"
                    text: root.undoShown ? root.formatted(t.deleted, d.undo.key) : ""
                    color: "white"
                    font.pixelSize: 13
                    elide: Text.ElideRight
                }
                Button {
                    objectName: "undo"
                    text: t.undo
                    flat: true
                    onClicked: { root.undoShown = false; host.send("undo") }
                    contentItem: Text { text: parent.text; color: "#9DB4FF"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    background: Item { }
                }
            }
        }

        // Uusi kenttä
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 4
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Edit {
                    id: addName
                    objectName: "addName"
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    placeholderText: t.add_name
                    invalid: d.addError !== ""
                    onAccepted: addValue.forceActiveFocus()
                }
                Edit {
                    id: addValue
                    objectName: "addValue"
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    placeholderText: t.add_value
                    onAccepted: addButton.clicked()
                }
                Button {
                    id: addButton
                    objectName: "add"
                    text: t.add_button
                    implicitHeight: 36
                    onClicked: host.send("add", { name: addName.text, value: addValue.text })
                    background: Rectangle { radius: 6; color: addButton.hovered ? c.accent_hover : c.accent }
                    contentItem: Text { text: addButton.text; color: "white"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 8; rightPadding: 8 }
                }
            }
            Text {
                objectName: "addError"
                visible: d.addError !== ""
                text: d.addError
                color: "#C62828"
                font.pixelSize: 12
            }
        }
    }

    // Uusi kenttä lisättiin: syöttökentät tyhjiksi
    property int addNonce: d.addNonce
    onAddNonceChanged: { addName.text = ""; addValue.text = "" }
}
