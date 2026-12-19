import QtQuick
import QtQuick.Controls

// Käynnistä-valikko (Qonduit-isäntä, TaskBar Shell.cpp:ssä): ponnahdusikkuna tehtäväpalkin yläpuolella. Valikon rakenteen antaa isäntä
// (host.data.items: moduulien valikko-osat tai isännän oletusvalikko); alivalikot avautuvat paikallaan (▸/▾). Näppäimet: ↑ ↓ liikkuu,
// Enter valitsee, → avaa ja ← sulkee alivalikon, Esc tyhjentää haun tai sulkee valikon. Kirjoittaminen hakee kaikista valikon kohdista (alivalikot mukaan lukien); Backspace poistaa merkin. Tapahtumat isännälle: choose {ref}, close. Rivillä voi olla kuvake (icon = data-URL);
// pitkä valikko vierittyy (host.data.maxHeight = suurin korkeus px).
// Jos tätä tiedostoa ei löydy, isäntä käyttää Qt:n QMenu-valikkoa.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    readonly property color base: Qt.rgba(Qt.color(c.taskbar_bg).r, Qt.color(c.taskbar_bg).g, Qt.color(c.taskbar_bg).b, 1)
    property var flat: []                // näkyvät rivit: {kind, label, enabled, ref, depth, submenu, key}
    property var expanded: ({})
    property string query: ""
    property int current: -1
    readonly property bool hasLeading: flat.some(r => r.icon !== "")   // kuvakkeille varataan yhteinen sarake
    property int itemsNonce: -1
    width: 320
    height: Math.min(list.height + 12, d.maxHeight !== undefined ? d.maxHeight : 640)   // pitkä valikko vierittyy
    color: base
    border.color: c.taskbar_border
    border.width: 1
    radius: 8
    focus: true

    function build() {
        const out = []
        if (query !== "") {   // haku: kaikki osuvat valittavat kohdat tasaisena listana
            const q = query.toLowerCase()
            out.push({ kind: "header", label: "Haku: " + query, enabled: true, ref: -1, depth: 0, submenu: false, key: "q", icon: "", open: false })
            let found = 0
            function scan(items) {
                for (let i = 0; i < items.length; ++i) {
                    const it = items[i]
                    if (it.kind === "submenu") scan(it.children)
                    else if (it.kind === "item" && it.enabled !== false && (it.label || "").toLowerCase().indexOf(q) >= 0) {
                        out.push({ kind: "item", label: it.label, enabled: true, ref: it.ref !== undefined ? it.ref : -1, depth: 0, submenu: false, key: "q" + (found++), icon: it.icon !== undefined ? it.icon : "", open: false })
                    }
                }
            }
            scan(d.items)
            if (found === 0) out.push({ kind: "header", label: "Ei tuloksia", enabled: true, ref: -1, depth: 0, submenu: false, key: "q-", icon: "", open: false })
            flat = out
            return
        }
        function walk(items, depth, prefix) {
            for (let i = 0; i < items.length; ++i) {
                const it = items[i], key = prefix + "/" + i
                out.push({ kind: it.kind, label: it.label !== undefined ? it.label : "", enabled: it.enabled !== false, ref: it.ref !== undefined ? it.ref : -1,
                           depth: depth, submenu: it.kind === "submenu", key: key,
                           icon: it.icon !== undefined ? it.icon : "", open: expanded[key] === true })
                if (it.kind === "submenu" && expanded[key] === true) walk(it.children, depth + 1, key)
            }
        }
        walk(d.items, 0, "")
        flat = out
    }
    function sync() { if (d.itemsNonce !== itemsNonce) { itemsNonce = d.itemsNonce; expanded = ({}); query = ""; build(); current = firstEnabled(0, 1) } }
    function setQuery(q) { query = q; build(); current = firstEnabled(0, 1); flick.contentY = 0 }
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

    // Näppäimet: sama käsittelijä sekä QML:n omille Keys-tapahtumille että isännän välittämille (host.keyPressed; ponnahdusikkuna ei saa Qt:ltä näppäinkohdistusta)
    function handleKey(key, text, mods) {
        if (key === Qt.Key_Escape) { if (query !== "") setQuery(""); else host.send("close") }
        else if (key === Qt.Key_Down) move(1)
        else if (key === Qt.Key_Up) move(-1)
        else if (key === Qt.Key_Return || key === Qt.Key_Enter) activate(current)
        else if (key === Qt.Key_Right) { if (selectable(current) && flat[current].submenu && !flat[current].open) toggle(current) }
        else if (key === Qt.Key_Left) { if (current >= 0 && flat[current].submenu && flat[current].open) toggle(current) }
        else if (key === Qt.Key_Backspace) { if (query === "") return false; setQuery(query.slice(0, -1)) }
        else if (text.length === 1 && text.charCodeAt(0) >= 32 && text.charCodeAt(0) !== 127 && !(mods & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) setQuery(query + text)
        else return false
        return true
    }
    Keys.onPressed: (event) => { if (handleKey(event.key, event.text, event.modifiers)) event.accepted = true }
    Connections { target: host; function onKeyPressed(key, text, modifiers) { root.handleKey(key, text, modifiers) } }

    onCurrentChanged: Qt.callLater(ensureVisible)
    function ensureVisible() {
        const it = rep.itemAt(current)
        if (!it) return
        if (it.y < flick.contentY) flick.contentY = it.y
        else if (it.y + it.height > flick.contentY + flick.height) flick.contentY = it.y + it.height - flick.height
    }

    Flickable {
        id: flick
        x: 6
        y: 6
        width: parent.width - 12
        height: parent.height - 12
        contentWidth: width
        contentHeight: list.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

    Column {
        id: list
        width: flick.width
        spacing: 2
        Repeater {
            id: rep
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
                    color: c.taskbar_border
                }
                Text {   // otsikko
                    visible: modelData.kind === "header"
                    anchors.verticalCenter: parent.verticalCenter
                    x: 12
                    width: parent.width - 24
                    text: modelData.label
                    color: c.taskbar_text_muted
                    font.pixelSize: 12
                    font.bold: true
                    elide: Text.ElideRight
                }
                Rectangle {   // valittava rivi
                    visible: modelData.kind === "item" || modelData.kind === "submenu"
                    anchors.fill: parent
                    radius: 6
                    color: root.current === index && modelData.enabled ? c.taskbar_hover : "transparent"
                    Image {   // kuvake (data-URL)
                        visible: modelData.icon !== ""
                        source: modelData.icon
                        x: 10 + modelData.depth * 18
                        width: 20
                        height: 20
                        anchors.verticalCenter: parent.verticalCenter
                        sourceSize: Qt.size(40, 40)
                        smooth: true
                        opacity: modelData.enabled ? 1 : 0.5
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        x: 12 + modelData.depth * 18 + (root.hasLeading ? 28 : 0)
                        width: parent.width - 36 - modelData.depth * 18 - (root.hasLeading ? 28 : 0)
                        text: modelData.label
                        color: modelData.enabled ? c.taskbar_text : c.taskbar_text_muted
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
                        color: c.taskbar_text_muted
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
}
