import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Tehtäväpalkki (Qonduit-isäntä, TaskBar Shell.cpp:ssä). Isäntä antaa tilan (host.data) ja ottaa vastaan tapahtumat:
// Moduuli lähettää tämän tiedoston `set_shell_qml`-viestillä (protokolla 13.6); isäntä ei sisällä omaa ulkoasua. Data: colors, flags, tasks, workspaces,
// notice, startText, startIcon (isäntä) sekä locale, timeFormat, dateFormat (moduuli).
//   trayGeometry {id, x, y, w, h}    XEmbed-kuvakkeen paikka (embed: true), jonka päälle isäntä upottaa ohjelman ikkunan
//   tray {id, button, x, y, delta}   ilmoitusalueen kuvaketta painettiin (button: left, right, middle, scroll, hscroll)
// Ilmoitusalueen lisädata moduulilta: trayHidden (piilotettavat appId:t), trayOrder (järjestys appId:llä)
//   start {x}     Käynnistä-painiketta painettiin (x = painikkeen vasen reuna palkissa)
//   task {id}     ikkunapainiketta painettiin       workspace {index}   työtilapainiketta painettiin
//   taskMenu {id, x, y}   ikkunapainiketta painettiin oikealla painikkeella (x, y = valikon paikka palkin koordinaateissa)
// Värit tulevat teemasta (spec/theme.xml), tekstit kielipaketista (spec/strings.xml). Jos tätä tiedostoa ei löydy, isäntä käyttää
// Qt-widgetteihin perustuvaa tehtäväpalkkia. Taustan (palkin väri ja yläreunus) piirtää isäntä.
Item {
    id: root
    readonly property var d: host.data
    readonly property var c: d.colors
    property var tasks: []
    property var workspaces: ({ count: 1, current: 0, names: [] })
    property string notice: ""
    property int tasksNonce: -1
    property int wsNonce: -1
    property var tray: []
    // Ilmoitusalue: moduuli voi piilottaa kuvakkeita (data.trayHidden: lista appId-tunnuksia) ja asettaa järjestyksen (data.trayOrder: appId-lista ensin)
    readonly property var shownTray: {
        const hidden = d.trayHidden ? d.trayHidden : []
        const order = d.trayOrder ? d.trayOrder : []
        const list = tray.filter(t => hidden.indexOf(t.appId) < 0)
        const rank = t => { const i = order.indexOf(t.appId); return i < 0 ? order.length : i }
        return list.map((t, i) => ({ t: t, i: i })).sort((a, b) => (rank(a.t) - rank(b.t)) || (a.i - b.i)).map(x => x.t)
    }
    property int trayNonce: -1
    property date now: new Date()   // kello: moduuli antaa kielen ja muodot (d.locale, d.timeFormat, d.dateFormat), QML pitää ajan
    readonly property string clockTime: d.timeFormat ? now.toLocaleTimeString(Qt.locale(d.locale), d.timeFormat) : ""
    readonly property string clockDate: d.dateFormat ? now.toLocaleDateString(Qt.locale(d.locale), d.dateFormat) : ""
    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }

    // Listat vaihtuvat vain, kun isäntä kasvattaa niiden tunnistetta: kellon päivitys joka sekunti ei saa uudelleenrakentaa painikkeita
    function sync() {
        if (d.tasksNonce !== tasksNonce) { tasksNonce = d.tasksNonce; tasks = d.tasks }
        if (d.wsNonce !== wsNonce) { wsNonce = d.wsNonce; workspaces = d.workspaces }
        if (d.trayNonce !== trayNonce) { trayNonce = d.trayNonce; tray = d.tray }
        notice = d.notice
    }
    Connections { target: host; function onDataChanged() { root.sync() } }
    Component.onCompleted: sync()

    component Flat: Button {
        id: b
        property bool active: false
        property bool urgent: false   // ohjelma pyytää huomiota
        property bool bold: false
        property string tip: ""
        hoverEnabled: true
        implicitHeight: 34
        leftPadding: 14
        rightPadding: 14
        ToolTip.visible: hovered && tip !== ""
        ToolTip.delay: 600
        ToolTip.text: tip
        background: Rectangle {
            radius: 8
            color: b.urgent ? Qt.rgba(Qt.color(c.notice).r, Qt.color(c.notice).g, Qt.color(c.notice).b, 0.35) : (b.active ? c.taskbar_active : (b.hovered ? c.taskbar_hover : "transparent"))
            border.width: b.urgent ? 1 : 0
            border.color: c.notice
            Rectangle {   // aktiivisen ikkunan korostus
                visible: b.active
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                height: 3
                radius: 1.5
                color: c.accent
            }
        }
        contentItem: Text {
            text: b.text
            color: c.taskbar_text
            font.pixelSize: 13
            font.bold: b.bold
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: c.taskbar_border }   // yläreunus

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 8
        anchors.rightMargin: 16
        spacing: 6

        Flat {
            id: startButton
            objectName: "start"
            visible: d.flags.start
            bold: true
            text: d.startText
            leftPadding: d.startIcon !== "" ? 40 : 14
            onClicked: host.send("start", { x: startButton.x })
            Image {
                visible: d.startIcon !== ""
                source: d.startIcon
                width: 24
                height: 24
                anchors.left: parent.left
                anchors.leftMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                smooth: true
            }
        }

        Row {
            visible: d.flags.windows && workspaces.count > 1
            spacing: 2
            Repeater {
                model: workspaces.count > 1 ? workspaces.count : 0
                delegate: Flat {
                    required property int index
                    objectName: "ws:" + index
                    active: index === workspaces.current
                    text: index < workspaces.names.length && workspaces.names[index] !== "" ? workspaces.names[index] : String(index + 1)
                    onClicked: host.send("workspace", { index: index })
                }
            }
        }

        Item {
            id: taskArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: d.flags.windows
            Row {
                spacing: 6
                anchors.verticalCenter: parent.verticalCenter
                Repeater {
                    model: root.tasks
                    delegate: Flat {
                        required property var modelData
                        objectName: "task:" + modelData.id
                        active: modelData.active
                        urgent: modelData.urgent === true
                        text: modelData.title
                        tip: modelData.title
                        width: Math.min(176, Math.max(70, (taskArea.width - 6 * (root.tasks.length - 1)) / Math.max(1, root.tasks.length)))
                        onClicked: host.send("task", { id: modelData.id })
                        // Oikea painike: isäntä kertoo moduulille (task_menu_request), joka määrittelee valikon (protokolla 14)
                        function menu() {
                            const p = mapToItem(null, 0, height)
                            host.send("taskMenu", { id: modelData.id, x: Math.round(p.x), y: Math.round(p.y) })
                        }
                        function rightClick() { menu() }   // testit
                        MouseArea {
                            anchors.fill: parent
                            acceptedButtons: Qt.RightButton
                            onClicked: parent.menu()
                        }
                    }
                }
            }
        }
        Item { Layout.fillWidth: true; visible: !d.flags.windows }

        Text {
            objectName: "notice"
            visible: root.notice !== ""
            text: root.notice
            color: c.notice
            font.pixelSize: 13
            elide: Text.ElideRight
            Layout.maximumWidth: 360
        }

        // Ilmoitusalue (StatusNotifierItem): isäntä antaa kuvakkeet (id, title, tip, icon = data-URL, status); klikkaus lähtee tapahtumana tray
        Row {
            objectName: "tray"
            visible: root.shownTray.length > 0
            Layout.alignment: Qt.AlignVCenter
            spacing: 4
            Repeater {
                model: root.shownTray
                delegate: Rectangle {
                    id: ti
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.tip
                    activeFocusOnTab: !modelData.embed
                    // Näppäimistö: Enter/Väli = vasen painike, Menu/Shift+F10 = valikko, ←/→ siirtää kohdistusta kuvakkeiden välillä
                    Keys.onReturnPressed: send("left", 0)
                    Keys.onEnterPressed: send("left", 0)
                    Keys.onSpacePressed: send("left", 0)
                    Keys.onMenuPressed: send("right", 0)
                    Keys.onPressed: function (e) { if (e.key === Qt.Key_F10 && (e.modifiers & Qt.ShiftModifier)) { send("right", 0); e.accepted = true } }
                    Keys.onLeftPressed: nextItemInFocusChain(false).forceActiveFocus()
                    Keys.onRightPressed: nextItemInFocusChain(true).forceActiveFocus()
                    border.width: activeFocus ? 2 : 0
                    border.color: c.accent
                    required property var modelData
                    objectName: "tray:" + (modelData.embed ? "x" : "") + modelData.id
                    width: 30
                    height: 30
                    radius: 7
                    color: tiArea.containsMouse ? c.taskbar_hover : "transparent"
                    // XEmbed-kuvake (embed: true): isäntä upottaa ohjelman oman ikkunan tämän kohdan päälle; QML kertoo vain paikan
                    property string lastGeometry: ""
                    function report() {
                        const p = ti.mapToItem(null, 0, 0)
                        const g = Math.round(p.x) + "," + Math.round(p.y) + "," + ti.width + "," + ti.height
                        if (g === lastGeometry) return
                        lastGeometry = g
                        host.send("trayGeometry", { id: modelData.id, x: Math.round(p.x), y: Math.round(p.y), w: ti.width, h: ti.height })
                    }
                    Timer { running: modelData.embed === true; interval: 250; repeat: true; triggeredOnStart: true; onTriggered: ti.report() }
                    function send(button, delta) {
                        const p = ti.mapToItem(null, 0, ti.height)
                        host.send("tray", { id: modelData.id, button: button, x: Math.round(p.x), y: Math.round(p.y), delta: delta })
                    }
                    function click() { send("left", 0) }              // testit
                    function rightClick() { send("right", 0) }
                    function middleClick() { send("middle", 0) }
                    Image {
                        anchors.centerIn: parent
                        width: 20
                        height: 20
                        source: modelData.icon
                        visible: modelData.icon !== "" && !modelData.embed
                        sourceSize: Qt.size(40, 40)
                        smooth: true
                    }
                    Text {   // ei kuvaketta: otsikon alkukirjain
                        anchors.centerIn: parent
                        visible: modelData.icon === "" && !modelData.embed
                        text: modelData.title.length ? modelData.title.charAt(0).toUpperCase() : "?"
                        color: c.taskbar_text
                        font.pixelSize: 14
                    }
                    Rectangle {   // huomiota vaativa
                        visible: modelData.status === "NeedsAttention"
                        width: 8; height: 8; radius: 4
                        color: c.notice
                        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 3
                    }
                    MouseArea {
                        id: tiArea
                        anchors.fill: parent
                        hoverEnabled: true
                        enabled: !modelData.embed
                        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                        onClicked: function (m) { ti.send(m.button === Qt.RightButton ? "right" : m.button === Qt.MiddleButton ? "middle" : "left", 0) }
                        onWheel: function (w) { if (w.angleDelta.y !== 0) ti.send("scroll", w.angleDelta.y); if (w.angleDelta.x !== 0) ti.send("hscroll", w.angleDelta.x) }
                    }
                    // Vihje: oma kevyt laatikko (ei ToolTip-ponnahdusta): ei ota hiiritapahtumia, joten se ei estä kuvakkeen valikon avaamista, ja se asettuu
                    // kuvakkeen viereen (ei sen päälle), koska palkki on niin matala, että ponnahdus jäisi kuvakkeen ja hiiren alle
                    Timer { id: tipDelay; interval: 500; running: tiArea.containsMouse && modelData.tip !== "" }
                    Rectangle {
                        id: tipBox
                        objectName: "tip:" + modelData.id
                        visible: tiArea.containsMouse && !tipDelay.running && modelData.tip !== ""
                        enabled: false
                        z: 100
                        height: tipText.implicitHeight + 10
                        width: tipText.implicitWidth + 16
                        radius: 6
                        color: c.taskbar_bg
                        border.color: c.taskbar_border
                        border.width: 1
                        readonly property bool fitsLeft: ti.mapToItem(root, 0, 0).x - width - 6 >= 0
                        x: fitsLeft ? -width - 6 : ti.width + 6
                        y: (ti.height - height) / 2
                        Text {
                            id: tipText
                            anchors.centerIn: parent
                            text: modelData.tip.split("\n").slice(0, 2).join("\n")
                            color: c.taskbar_text
                            font.pixelSize: 12
                        }
                    }
                }
            }
        }

        Column {
            visible: d.flags.clock
            Layout.alignment: Qt.AlignVCenter
            Text {
                objectName: "clockTime"
                anchors.right: parent.right
                text: root.clockTime
                color: c.taskbar_text
                font.pixelSize: 14
                font.bold: true
            }
            Text {
                objectName: "clockDate"
                anchors.right: parent.right
                text: root.clockDate
                color: c.taskbar_text_muted
                font.pixelSize: 11
            }
        }
    }
}
