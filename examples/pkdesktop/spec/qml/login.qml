import QtQuick
import QtQuick.Controls

// The login screen (the PKDesktop module, LoginUi.java). The text, colors and state come from the module (host.data); the QML only draws.
// Tapahtumat moduulille: submit {username, password, confirm}, toggle, shutdown.
// Change the look by editing this file; texts: spec/screens.xml, colors and dimensions: spec/theme.xml.
Item {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    property date now: new Date()

    // The user switched the mode (login/creation): the fields to the start. A wrong password: only the password fields are cleared.
    property int modeNonce: d.modeNonce
    property int passwordNonce: d.passwordNonce
    onModeNonceChanged: {
        username.text = d.username
        password.text = ""
        confirm.text = "";
        (d.focusPassword ? password : username).forceActiveFocus();
    }
    onPasswordNonceChanged: {
        password.text = ""
        confirm.text = ""
        password.forceActiveFocus()
    }

    function submit() {
        if (d.busy) return
        host.send("submit", { username: username.text, password: password.text, confirm: confirm.text })
    }

    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }

    component Field: TextField {
        id: field
        width: parent.width
        height: 42
        color: c.text
        placeholderTextColor: c.text_muted
        font.pixelSize: 15
        leftPadding: 14
        rightPadding: 14
        selectionColor: c.accent
        background: Rectangle {
            radius: d.controlRadius
            color: field.activeFocus ? c.field_bg_focus : c.field_bg
            border.color: field.activeFocus ? c.accent : c.field_border
            border.width: 1
        }
        onAccepted: root.submit()
    }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 60
        spacing: 4
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.now.toLocaleTimeString(Qt.locale(d.locale), d.timeFormat)
            color: c.text
            font.pixelSize: d.clockBigSize
            font.weight: Font.Light
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.now.toLocaleDateString(Qt.locale(d.locale), d.dateFormat)
            color: c.text_muted
            font.pixelSize: 22
        }
    }

    Rectangle {
        id: card
        width: 380
        height: form.implicitHeight + 52
        x: (root.width - width) / 2
        y: Math.max(200, (root.height - height) / 2 + 40)
        radius: d.cardRadius
        color: c.card_bg
        border.color: c.card_border
        border.width: 1
        opacity: 0
        Component.onCompleted: {
            opacity = 1;
            (d.focusPassword ? password : username).forceActiveFocus();
        }
        Behavior on opacity { NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }

        Column {
            id: form
            x: 32
            y: 28
            width: parent.width - 64
            spacing: 10

            Text {
                width: parent.width
                text: d.title
                color: c.text
                font.pixelSize: 24
                font.bold: true
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
            }
            Text {
                width: parent.width
                text: d.subtitle
                color: c.text_muted
                font.pixelSize: 12
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
            }
            Item { width: 1; height: 8 }
            Field { id: username; objectName: "username"; text: d.username; placeholderText: d.usernamePlaceholder }
            Field { id: password; objectName: "password"; echoMode: TextInput.Password; placeholderText: d.passwordPlaceholder }
            Field { id: confirm; objectName: "confirm"; echoMode: TextInput.Password; placeholderText: d.confirmPlaceholder; visible: d.showConfirm }
            Text {
                objectName: "error"
                width: parent.width
                text: d.error
                visible: text !== ""
                color: c.error
                font.pixelSize: 13
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
            }
            Item { width: 1; height: 4 }
            Button {
                id: submitButton
                objectName: "submit"
                width: parent.width
                height: 44
                text: d.submit
                enabled: !d.busy
                onClicked: root.submit()
                background: Rectangle { radius: d.controlRadius; color: !submitButton.enabled ? c.button_disabled : (submitButton.hovered ? c.accent_hover : c.accent) }
                contentItem: Text { text: submitButton.text; color: "white"; font.pixelSize: 14; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                id: toggleButton
                objectName: "toggle"
                width: parent.width
                height: 32
                text: d.link
                visible: d.showLink
                onClicked: host.send("toggle")
                background: Item { }
                contentItem: Text { text: toggleButton.text; color: toggleButton.hovered ? c.text : c.text_muted; font.pixelSize: 13; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
    }

    Button {
        id: shutdownButton
        objectName: "shutdown"
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 30
        text: d.shutdown
        onClicked: host.send("shutdown")
        background: Rectangle { radius: 10; color: shutdownButton.hovered ? c.taskbar_hover : "transparent" }
        contentItem: Text { text: shutdownButton.text; color: shutdownButton.hovered ? c.text : c.text_muted; font.pixelSize: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
    }
}
