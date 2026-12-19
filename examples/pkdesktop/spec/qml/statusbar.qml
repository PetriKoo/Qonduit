import QtQuick

// Säiliöikkunan tilarivi (Qonduit-isäntä, ContainerView): moduulin asettama teksti olion `status`-kentästä (esim. tilauksen yhteenveto "Tuotteita: 3   Yhteensä: 13,50 €").
// Moduuli lähettää tämän `set_shell_qml`-viestillä (target statusbar, protokolla 13.6). host.data: text, colors (panel_bg, panel_text, field_border, accent);
// moduulin data voi antaa `height` (px, oletus 26). Rivi piilotetaan, kun teksti on tyhjä. Ilman tätä isäntä käyttää QLabelia.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    color: c ? c.panel_bg : "transparent"

    Rectangle { width: parent.width; height: 1; color: c ? c.field_border : "transparent" }
    Text {
        objectName: "text"
        x: 10
        width: parent.width - 20
        anchors.verticalCenter: parent.verticalCenter
        text: d.text !== undefined ? d.text : ""
        color: c ? c.panel_text : "black"
        font.pixelSize: 13
        elide: Text.ElideRight
        Accessible.role: Accessible.StatusBar
        Accessible.name: text
    }
}
