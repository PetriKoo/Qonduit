import QtQuick
import QtQuick.Controls

// MDI-ikkunan otsikkopalkki (Qonduit-isäntä, WindowFrame.cpp). Moduuli lähettää tämän `set_shell_qml`-viestillä (target windowframe, protokolla 13.6);
// uudet ikkunat saavat kehyksen siitä (jo auki olevat säilyttävät omansa). Koko kehyksen pinta (reunus ja otsikkopalkki) on tätä QML:ää; isäntä asettaa ikkunan sisällön reunusten ja otsikon sisään ja hoitaa koonmuutoksen reunoista.
// host.data: colors (frame_active, frame_active_text, frame_inactive, frame_inactive_text, accent), texts (minimize, maximize, restore, close: painikkeiden vihjeet kielipaketista), title, active, maximized; titleHeight ja border (px; moduulin data voi
// antaa ne: oletus 30 ja 4), joita isäntä käyttää asettelussaan.
// Tapahtumat isännälle: activate (painallus), move {dx, dy} (otsikon raahaus), moveEnd {x, y} (kehyksen koordinaateissa; raahaus päättyi: reunassa ikkuna kiinnittyy: vasen/oikea = puolikas, ylä = suurennus), minimize, maximize (myös kaksoisklikkaus), close, menu {x, y} (oikea painike otsikkopalkissa; kehyksen koordinaateissa).
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    readonly property color fg: d.active ? c.frame_active_text : c.frame_inactive_text
    color: d.active ? c.frame_active : c.frame_inactive

    component Glyph: Rectangle {
        id: g
        property string glyph: ""
        property bool danger: false
        property string tip: ""
        signal clicked()
        function click() { clicked() }   // testit kutsuvat click()-metodia kuten painikkeen
        height: Math.max(14, d.titleHeight - 8)   // painikkeet skaalautuvat otsikkopalkin korkeuden mukana
        width: Math.round(height * 1.27)
        radius: Math.max(3, Math.round(height / 4.4))
        anchors.verticalCenter: parent.verticalCenter
        color: area.containsMouse ? (danger ? "#E5484D" : Qt.rgba(root.fg.r, root.fg.g, root.fg.b, 0.18)) : "transparent"
        Text { anchors.centerIn: parent; text: g.glyph; color: g.danger && area.containsMouse ? "white" : root.fg; font.pixelSize: Math.max(9, Math.round(g.height * 0.64)) }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: g.clicked() }
        ToolTip.visible: area.containsMouse && tip !== ""
        ToolTip.delay: 600
        ToolTip.text: tip
        Accessible.role: Accessible.Button
        Accessible.name: tip
    }

    // Otsikkopalkki: koko kehyksen pinta on tätä QML:ää (reunus on taustaväri), otsikkopalkki on reunuksen sisällä ylhäällä ja ikkunan sisältö sen alla.
    // Reunuksen kohdalla ei ole hiirikohteita, joten isäntä saa tapahtuman ja hoitaa koonmuutoksen.
    Item {
        id: bar
        x: d.border
        y: d.border
        width: root.width - 2 * d.border
        height: d.titleHeight

        // Raahaus: osoitin pysyy otsikon päällä ikkunan siirtyessä mukana, joten liike on suoraan siirtymä
        MouseArea {
            id: drag
            objectName: "titlebar"
            anchors.fill: parent
            property real px: 0
            property real py: 0
            property bool moved: false
            function doubleClick() { host.send("maximize") }
            function release(x, y) { host.send("moveEnd", { x: x, y: y }) }   // testit
            onPressed: function (m) { px = m.x; py = m.y; moved = false; host.send("activate") }
            onPositionChanged: function (m) { if (pressed) { moved = true; host.send("move", { dx: Math.round(m.x - px), dy: Math.round(m.y - py) }) } }
            onReleased: function (m) { if (moved) { const p = drag.mapToItem(root, m.x, m.y); host.send("moveEnd", { x: Math.round(p.x), y: Math.round(p.y) }) } }   // reunaan raahaus: isäntä kiinnittää ikkunan
            onDoubleClicked: host.send("maximize")
        }

        // Oikea painike otsikkopalkissa: ikkunan valikko (isäntä kysyy sisällön moduulilta, protokolla 14)
        MouseArea {
            objectName: "titlebar-menu"
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            function rightClick() { host.send("menu", { x: 10, y: height }) }   // testit
            onClicked: function (m) {
                host.send("activate")
                const p = mapToItem(root, m.x, m.y)
                host.send("menu", { x: Math.round(p.x), y: Math.round(p.y) })
            }
        }

        Text {
            objectName: "title"
            Accessible.role: Accessible.TitleBar
            Accessible.name: d.title
            anchors.verticalCenter: parent.verticalCenter
            x: 12
            width: parent.width - buttons.width - 28
            text: d.title
            color: root.fg
            font.pixelSize: Math.max(10, Math.round(d.titleHeight * 0.43))
            font.bold: d.active
            elide: Text.ElideRight
        }

        Row {
            id: buttons
            anchors.right: parent.right
            anchors.rightMargin: 6
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Glyph { objectName: "btn:minimize"; glyph: "–"; tip: d.texts ? d.texts.minimize : ""; onClicked: host.send("minimize") }
            Glyph { objectName: "btn:maximize"; glyph: d.maximized ? "❐" : "□"; tip: d.texts ? (d.maximized ? d.texts.restore : d.texts.maximize) : ""; onClicked: host.send("maximize") }
            Glyph { objectName: "btn:close"; glyph: "✕"; danger: true; tip: d.texts ? d.texts.close : ""; onClicked: host.send("close") }
        }
    }
}
