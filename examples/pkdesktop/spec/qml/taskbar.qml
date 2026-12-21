import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Taskbar (Qonduit host, TaskBar in Shell.cpp). The host gives the state (host.data) and receives the events:
// The module sends this file with the `set_shell_qml` message (protocol 13.6); the host contains no look of its own. Data: colors, flags, tasks, workspaces,
// notice, startText, startIcon (host) and locale, timeFormat, dateFormat (module).
//   trayGeometry {id, x, y, w, h}    the position of an XEmbed icon (embed: true), over which the host embeds the program's window
//   tray {id, button, x, y, delta}   a notification area icon was pressed (button: left, right, middle, scroll, hscroll)
// Extra notification area data from the module: trayHidden (the appIds to hide), trayOrder (the order by appId)
//   start {x}     the Start button was pressed (x = the button's left edge in the bar)
//   task {id}     a window button was pressed       workspace {index}   a workspace button was pressed
//   taskMenu {id, x, y}   a window button was pressed with the right button (x, y = the menu's position in the bar's coordinates)
// The colors come from the theme (spec/theme.xml), the texts from the language pack (spec/strings.xml). If this file is not found, the host uses
// a taskbar based on Qt widgets. The host draws the background (the bar's color and top edge).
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
    // Notification area: the module can hide icons (data.trayHidden: a list of appIds) and set the order (data.trayOrder: an appId list first)
    readonly property var shownTray: {
        const hidden = d.trayHidden ? d.trayHidden : []
        const order = d.trayOrder ? d.trayOrder : []
        const list = tray.filter(t => hidden.indexOf(t.appId) < 0)
        const rank = t => { const i = order.indexOf(t.appId); return i < 0 ? order.length : i }
        return list.map((t, i) => ({ t: t, i: i })).sort((a, b) => (rank(a.t) - rank(b.t)) || (a.i - b.i)).map(x => x.t)
    }
    property int trayNonce: -1
    property date now: new Date()   // clock: the module gives the language and formats (d.locale, d.timeFormat, d.dateFormat), the QML keeps the time
    readonly property string clockTime: d.timeFormat ? now.toLocaleTimeString(Qt.locale(d.locale), d.timeFormat) : ""
    readonly property string clockDate: d.dateFormat ? now.toLocaleDateString(Qt.locale(d.locale), d.dateFormat) : ""
    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }

    // The lists change only when the host increments their identifier: updating the clock every second must not rebuild the buttons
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
        property bool urgent: false   // the program asks for attention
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
            Rectangle {   // the active window's highlight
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

    Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: c.taskbar_border }   // top edge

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
                        // Right button: the host tells the module (task_menu_request), which defines the menu (protocol 14)
                        function menu() {
                            const p = mapToItem(null, 0, height)
                            host.send("taskMenu", { id: modelData.id, x: Math.round(p.x), y: Math.round(p.y) })
                        }
                        function rightClick() { menu() }   // tests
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

        // Notification area (StatusNotifierItem): the host gives the icons (id, title, tip, icon = data URL, status); a click goes out as the event tray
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
                    // Keyboard: Enter/Space = left button, Menu/Shift+F10 = menu, ←/→ moves the focus between the icons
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
                    // XEmbed icon (embed: true): the host embeds the program's own window over this spot; the QML only tells the position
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
                    function click() { send("left", 0) }              // tests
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
                    Text {   // no icon: the title's first letter
                        anchors.centerIn: parent
                        visible: modelData.icon === "" && !modelData.embed
                        text: modelData.title.length ? modelData.title.charAt(0).toUpperCase() : "?"
                        color: c.taskbar_text
                        font.pixelSize: 14
                    }
                    Rectangle {   // needs attention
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
                    // Tooltip: an own light box (not a ToolTip popup): it takes no mouse events, so it does not prevent opening the icon's menu, and it sits
                    // next to the icon (not over it), because the bar is so low that a popup would end up under the icon and the mouse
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
