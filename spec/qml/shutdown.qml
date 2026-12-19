import QtQuick
import QtQuick.Controls

// Sammutusvahvistus (Qonduit-isäntä, ShutdownDialog Shell.cpp:ssä). Moduuli lähettää tämän `set_shell_qml`-viestillä (target shutdown, protokolla 13.6). Värit tulevat teemasta (spec/theme.xml), tekstit isännän kielipaketista
// (spec/strings.xml: shutdown.title, shutdown.question, button.yes, button.no) isäntä antaa ne QML:lle (host.data).
// Vastaus menee isännälle tapahtumana answer {button: "yes" | "no"}. Esc = Ei; kohdistus alkaa turvallisesta vaihtoehdosta (Ei).
// Jos moduuli ei ole lähettänyt tätä, isäntä käyttää Qt:n tavallista valintaikkunaa.
Rectangle {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    color: c.panel_bg
    border.color: "#8B90A8"
    border.width: 1
    focus: true

    function choose(id) { host.send("answer", { button: id }) }
    Keys.onEscapePressed: choose("no")
    Keys.onReturnPressed: choose("no")   // ellei kohdistus ole painikkeella: turvallinen vaihtoehto
    Keys.onEnterPressed: choose("no")

    Row {
        x: 24
        y: 24
        spacing: 18
        Rectangle {
            width: 44
            height: 44
            radius: 22
            color: "#C62828"
            Text { anchors.centerIn: parent; text: "⏻"; color: "white"; font.pixelSize: 24 }
        }
        Column {
            spacing: 6
            Text { objectName: "title"; text: d.title; color: c.panel_text; font.pixelSize: 18; font.bold: true }
            Text { objectName: "question"; text: d.question; color: c.panel_text; font.pixelSize: 14; opacity: 0.85 }
        }
    }

    Row {
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 20
        spacing: 10

        Button {
            id: yesButton
            objectName: "btn:yes"
            text: d.yes
            width: 96
            height: 38
            onClicked: root.choose("yes")
            Keys.onReturnPressed: clicked()
            Keys.onEnterPressed: clicked()
            background: Rectangle { radius: 6; color: yesButton.hovered ? "#D84343" : "#C62828"; border.width: yesButton.activeFocus ? 2 : 0; border.color: "#1E2130" }
            contentItem: Text { text: yesButton.text; color: "white"; font.pixelSize: 14; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        }
        Button {
            id: noButton
            objectName: "btn:no"
            text: d.no
            width: 96
            height: 38
            focus: true
            onClicked: root.choose("no")
            Keys.onReturnPressed: clicked()
            Keys.onEnterPressed: clicked()
            Component.onCompleted: forceActiveFocus()
            background: Rectangle { radius: 6; color: noButton.hovered ? c.accent_hover : c.accent; border.width: noButton.activeFocus ? 2 : 0; border.color: "#1E2130" }
            contentItem: Text { text: noButton.text; color: "white"; font.pixelSize: 14; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        }
    }
}
