import QtQuick

// The welcome screen (the PKDesktop module, LoginUi.java): the logo and a greeting. The logo comes as a data address (host.data.logo), the text host.data.greeting.
Item {
    readonly property var d: host.data
    readonly property var c: d.colors

    Column {
        anchors.centerIn: parent
        spacing: 20
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: d.logo
            width: Math.max(48, parent.parent.width * d.logoPercent / 100)
            fillMode: Image.PreserveAspectFit
            smooth: true
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: d.greeting
            color: c.text
            font.pixelSize: 30
        }
    }
}
