import QtQuick
import QtQuick.Controls

// Kontekstivalikko (Qonduit-isäntä, ObjectDesktop::popupMenu): ponnahdusikkuna hiiren kohdalla (olion valikko sekä työpöydän ja säiliön tyhjän kohdan valikko).
// Moduuli lähettää tämän `set_shell_qml`-viestillä (target contextmenu, protokolla 13.6). host.data.items on valikon rivit (`kind`: item, separator, header,
// submenu + children; label, enabled, ref; valinnaiset icon (data-URL), shortcut (esim. "Ctrl+Q"), check ("check" tai "radio") ja checked), colors (panel_bg, panel_text, accent, field_border) teemasta. Alivalikot avautuvat paikallaan (▸/▾).
// Näppäimet: ↑ ↓ liikkuu, Enter valitsee, → avaa ja ← sulkee alivalikon, Esc sulkee valikon. Tapahtumat isännälle: choose {ref}, close.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    property var flat: []                // näkyvät rivit: {kind, label, enabled, ref, depth, submenu, key}
    property var expanded: ({})
    property int current: -1
    // Kuvakkeille ja valintamerkeille varataan yhteinen sarake, jos jollain rivillä on sellainen
    readonly property bool hasLeading: flat.some(r => r.icon !== "" || r.check !== "")
    property int itemsNonce: -1
    width: 240
    height: list.height + 12
    color: c.panel_bg
    border.color: c.field_border
    border.width: 1
    radius: 8
    focus: true

    function build() {
        const out = []
        function walk(items, depth, prefix) {
            for (let i = 0; i < items.length; ++i) {
                const it = items[i], key = prefix + "/" + i
                out.push({ kind: it.kind, label: it.label !== undefined ? it.label : "", enabled: it.enabled !== false, ref: it.ref !== undefined ? it.ref : -1,
                           depth: depth, submenu: it.kind === "submenu", key: key,
                           icon: it.icon !== undefined ? it.icon : "", shortcut: it.shortcut !== undefined ? it.shortcut : "",
                           check: it.check !== undefined ? it.check : "", checked: it.checked === true, open: expanded[key] === true })
                if (it.kind === "submenu" && expanded[key] === true) walk(it.children, depth + 1, key)
            }
        }
        walk(d.items, 0, "")
        flat = out
    }
    function sync() { if (d.itemsNonce !== itemsNonce) { itemsNonce = d.itemsNonce; expanded = ({}); build(); current = firstEnabled(0, 1) } }
    Connections { target: host; function onDataChanged() { root.sync() } }
    Component.onCompleted: sync()

    function selectable(i) { return i >= 0 && i < flat.length && flat[i].enabled && (flat[i].kind === "item" || flat[i].kind === "submenu") }
    function firstEnabled(from, step) {
        for (let i = from; i >= 0 && i < flat.length; i += step) if (selectable(i)) return i
        return -1
    }
    function move(step) {
        const start = current < 0 ? (step > 0 ? 0 : flat.length - 1) : current + step
        const i = firstEnabled(start, step)
        if (i >= 0) current = i
    }
    function toggle(i) {
        const key = flat[i].key
        const e = Object.assign({}, expanded)
        if (e[key]) delete e[key]; else e[key] = true
        expanded = e
        build()
    }
    function activate(i) {
        if (!selectable(i)) return
        if (flat[i].submenu) toggle(i); else host.send("choose", { ref: flat[i].ref })
    }

    // Näppäimet: sama käsittelijä QML:n omille Keys-tapahtumille ja isännän välittämille (host.keyPressed; ponnahdusikkuna ei saa Qt:ltä näppäinkohdistusta)
    function handleKey(key) {
        if (key === Qt.Key_Escape) host.send("close")
        else if (key === Qt.Key_Down) move(1)
        else if (key === Qt.Key_Up) move(-1)
        else if (key === Qt.Key_Return || key === Qt.Key_Enter) activate(current)
        else if (key === Qt.Key_Right) { if (selectable(current) && flat[current].submenu && !flat[current].open) toggle(current) }
        else if (key === Qt.Key_Left) { if (current >= 0 && flat[current].submenu && flat[current].open) toggle(current) }
        else return false
        return true
    }
    Keys.onPressed: (event) => { if (handleKey(event.key)) event.accepted = true }
    Connections { target: host; function onKeyPressed(key, text, modifiers) { root.handleKey(key) } }

    Column {
        id: list
        x: 6
        y: 6
        width: parent.width - 12
        spacing: 2
        Repeater {
            model: root.flat
            delegate: Item {
                id: row
                required property int index
                required property var modelData
                width: list.width
                height: modelData.kind === "separator" ? 9 : (modelData.kind === "header" ? 30 : 34)

                Rectangle {   // erotin
                    visible: modelData.kind === "separator"
                    anchors.verticalCenter: parent.verticalCenter
                    x: 6
                    width: parent.width - 12
                    height: 1
                    color: c.field_border
                }
                Text {   // otsikko
                    visible: modelData.kind === "header"
                    anchors.verticalCenter: parent.verticalCenter
                    x: 12
                    width: parent.width - 24
                    text: modelData.label
                    color: c.panel_text
                    opacity: 0.6
                    font.pixelSize: 12
                    font.bold: true
                    elide: Text.ElideRight
                }
                Rectangle {   // valittava rivi
                    visible: modelData.kind === "item" || modelData.kind === "submenu"
                    anchors.fill: parent
                    radius: 6
                    color: root.current === index && modelData.enabled ? c.accent : "transparent"
                    Image {   // kuvake
                        visible: modelData.icon !== "" && modelData.check === ""
                        source: modelData.icon
                        x: 10 + modelData.depth * 18
                        width: 16
                        height: 16
                        anchors.verticalCenter: parent.verticalCenter
                        sourceSize: Qt.size(32, 32)
                        smooth: true
                        opacity: modelData.enabled ? 1 : 0.5
                    }
                    Text {   // valintamerkki (✓) tai valintapainike (●); tyhjä, kun ei valittu
                        objectName: "check"
                        visible: modelData.check !== ""
                        x: 10 + modelData.depth * 18
                        width: 16
                        anchors.verticalCenter: parent.verticalCenter
                        horizontalAlignment: Text.AlignHCenter
                        text: modelData.checked ? (modelData.check === "radio" ? "●" : "✓") : ""
                        color: root.current === index && modelData.enabled ? "white" : c.panel_text
                        font.pixelSize: 13
                    }
                    Text {   // pikanäppäin
                        visible: modelData.shortcut !== "" && !modelData.submenu
                        anchors.right: parent.right
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.shortcut
                        color: root.current === index && modelData.enabled ? "white" : c.panel_text
                        opacity: 0.6
                        font.pixelSize: 12
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        x: 12 + modelData.depth * 18 + (root.hasLeading ? 22 : 0)
                        width: parent.width - 36 - modelData.depth * 18 - (root.hasLeading ? 22 : 0) - (modelData.shortcut !== "" ? 60 : 0)
                        text: modelData.label
                        color: root.current === index && modelData.enabled ? "white" : c.panel_text
                        opacity: modelData.enabled ? 1 : 0.6
                        font.pixelSize: 14
                        elide: Text.ElideRight
                    }
                    Text {
                        visible: modelData.submenu
                        anchors.right: parent.right
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.open ? "▾" : "▸"
                        color: c.panel_text
                        font.pixelSize: 12
                    }
                    MouseArea {
                        id: area
                        objectName: modelData.ref >= 0 ? "item:" + modelData.ref : (modelData.submenu ? "sub:" + modelData.key : "")
                        anchors.fill: parent
                        hoverEnabled: true
                        enabled: modelData.enabled
                        onEntered: root.current = index
                        onClicked: root.activate(index)
                        function click() { clicked(null) }   // testit kutsuvat click()-metodia kuten painikkeen
                        Accessible.name: modelData.label
                    }
                }
            }
        }
    }
}
