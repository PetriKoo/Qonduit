import QtQuick

// Ikonipaneeli (Qonduit-isäntä, ItemPane): työpöydän ja säiliöikkunoiden ikonit, valinta, valintakehys ja pudotuskorostus. Moduuli lähettää tämän
// `set_shell_qml`-viestillä (target iconpane, protokolla 13.6). Isäntä laskee asettelun ja hoitaa syötteet (klikkaus, raahaus, pudotus, vieritys, valikot);
// tämä tiedosto vain piirtää. host.data: items [{key, x, y, name, icon (data-URL)}] (näkyvät ikonit asettelun koordinaateissa), itemsNonce, scrollY,
// scrollbar {visible, x, w, h, thumbY, thumbH, hover, pressed} (Qt-palkki hoitaa syötteen, tämä piirtää), selected {avain: true}, dragActive, fileHover (avain tai ""), band {active, x, y, w, h} (paneelin koordinaatit), dropState (none | accept | deny), isRoot, onDark,
// colors (accent, drop_accept, drop_deny, desktop_text, panel_text), cellW, cellH, iconSize. Läpinäkyvä: tausta (taustakuva tai paneelin väri) tulee isännältä.
Item {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    readonly property color textColor: d.onDark ? c.desktop_text : c.panel_text
    // Isäntä antaa tilan vasta ensimmäisen päivityksen mukana: oletukset estävät virheet sitä ennen
    readonly property var sb: d.scrollbar ? d.scrollbar : ({ visible: false, x: 0, w: 0, h: 0, thumbY: 0, thumbH: 0, hover: false, pressed: false })
    readonly property var bandRect: d.band ? d.band : ({ active: false, x: 0, y: 0, w: 0, h: 0 })

    Repeater {
        model: d.items
        delegate: Item {
            id: cell
            required property var modelData
            objectName: "icon:" + modelData.key
            readonly property bool isSelected: d.selected[modelData.key] === true
            Accessible.role: Accessible.ListItem
            Accessible.name: modelData.name
            Accessible.selected: isSelected
            x: modelData.x
            y: modelData.y - d.scrollY
            width: d.cellW
            height: d.cellH
            opacity: d.dragActive && isSelected ? 0.35 : 1

            Rectangle {   // tiedosto putoamassa tähän ikoniin
                visible: d.fileHover === modelData.key
                anchors.fill: parent
                anchors.margins: 2
                radius: 8
                color: Qt.rgba(Qt.color(c.drop_accept).r, Qt.color(c.drop_accept).g, Qt.color(c.drop_accept).b, 0.24)
                border.color: c.drop_accept
                border.width: 2
            }
            Rectangle {   // valittu
                visible: cell.isSelected
                anchors.fill: parent
                anchors.margins: 2
                radius: 8
                color: Qt.rgba(Qt.color(c.accent).r, Qt.color(c.accent).g, Qt.color(c.accent).b, 0.27)
                border.color: Qt.rgba(Qt.color(c.accent).r, Qt.color(c.accent).g, Qt.color(c.accent).b, 0.7)
                border.width: 1
            }
            Image {
                objectName: "image"
                x: (parent.width - width) / 2
                y: 8
                width: d.iconSize
                height: d.iconSize
                source: modelData.icon
                smooth: true
                sourceSize: Qt.size(d.iconSize * 2, d.iconSize * 2)
            }
            Text {
                objectName: "name"
                x: 4
                y: 8 + d.iconSize + 6
                width: parent.width - 8
                height: parent.height - y - 4
                text: modelData.name
                color: root.textColor
                font.pixelSize: 12
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignTop
                wrapMode: Text.Wrap
                elide: Text.ElideRight
            }
        }
    }

    // Vierityspalkki: Qt hoitaa syötteen (raahaus, sivutus), tämä piirtää; d.scrollbar: visible, x, w, h, thumbY, thumbH, hover, pressed
    Item {
        objectName: "scrollbar"
        visible: root.sb.visible
        x: root.sb.x
        width: root.sb.w
        height: root.sb.h
        Rectangle {
            objectName: "thumb"
            x: (parent.width - width) / 2
            y: root.sb.thumbY
            width: root.sb.pressed || root.sb.hover ? 8 : 5
            height: root.sb.thumbH
            radius: width / 2
            color: Qt.rgba(root.textColor.r, root.textColor.g, root.textColor.b, root.sb.pressed ? 0.7 : root.sb.hover ? 0.5 : 0.3)
            Behavior on width { NumberAnimation { duration: 90 } }
        }
    }

    Rectangle {   // valintakehys
        objectName: "band"
        visible: root.bandRect.active
        x: root.bandRect.x
        y: root.bandRect.y
        width: Math.max(1, root.bandRect.w - 1)
        height: Math.max(1, root.bandRect.h - 1)
        color: Qt.rgba(Qt.color(c.accent).r, Qt.color(c.accent).g, Qt.color(c.accent).b, 0.24)
        border.color: c.accent
        border.width: 1
    }

    Rectangle {   // pudotuskorostus säiliöikkunan reunassa (työpöydällä ei: se peittäisi koko ruudun)
        objectName: "dropBorder"
        visible: d.dropState !== "none" && !d.isRoot
        anchors.fill: parent
        anchors.margins: 1
        color: "transparent"
        border.width: 2
        border.color: d.dropState === "accept" ? c.drop_accept : c.drop_deny
    }
}
