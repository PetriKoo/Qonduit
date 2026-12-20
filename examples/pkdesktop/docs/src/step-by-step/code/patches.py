"""The Java edits of the step-by-step guide.

Each patch replaces text that occurs exactly once in a file of the project. The guide shows them (docs/build.py: {{patch name}}) and
docs/check_guide_code.py applies them to a copy of the project, compiles the result and (with --e2e) runs docs/src/step-by-step/code/e2e_window_menu.py.
"""
PATCHES = []

def patch(name, file, old, new):
    PATCHES.append({"name": name, "file": file, "old": old, "new": new})

patch('menu-check', '../../java/src/qonduit/client/Menu.java',
      '    /** A copy of the item that is shown but greyed out (not selectable). */',
      '    /** A copy of the item with a check mark; {@code checked} is the current state (re-send the menu to change it). */\n    public static Map<String, Object> check(Map<String, Object> entry, boolean checked) {\n        Map<String, Object> m = new LinkedHashMap<>( entry );\n        m.put( "check", "check" );\n        m.put( "checked", checked );\n        return m;\n    }\n\n    /** A copy of the item that is shown but greyed out (not selectable). */')

patch('hostui-import', '../../java/src/qonduit/client/HostUi.java',
      'import java.util.function.Consumer;\n',
      'import java.util.function.BiConsumer;\nimport java.util.function.Consumer;\n')

patch('hostui-api', '../../java/src/qonduit/client/HostUi.java',
      '    /** A start menu item was chosen (the item\'s {@code id}). */',
      '    // --- window menu (protocol chapter 14) ---\n\n    /** What the host tells about a window when the user right-clicks its taskbar button or title bar. {@code xid} and {@code workspace} exist only for other programs\' windows. */\n    public record TaskInfo(int taskId, String title, boolean minimized, boolean maximized, boolean active, boolean above, boolean sticky,\n                           String owner, Long xid, Integer workspace, int x, int y) { }\n\n    private Consumer<TaskInfo> onTaskMenu;\n    private BiConsumer<Integer, String> onTaskMenuAction = (taskId, id) -> { };\n    private BiConsumer<String, Object> onShellQmlEventHandler = (name, value) -> { };\n\n    /** Subscribes to window menu requests: from now on this module decides the menu (the host stops showing its own). */\n    public void onTaskMenu(Consumer<TaskInfo> handler) {\n        this.onTaskMenu = handler;\n        host.send( Map.of( "action", "task_menu_subscribe" ) );\n    }\n\n    /** A choice in this module\'s window menu: the window\'s task id and the chosen item\'s id. */\n    public void onTaskMenuAction(BiConsumer<Integer, String> handler) { this.onTaskMenuAction = handler; }\n\n    /** Shows a menu for the window (build the items with {@link Menu}). */\n    public void popupTaskMenu(TaskInfo t, List<Map<String, Object>> items) {\n        Map<String, Object> m = new LinkedHashMap<>();\n        m.put( "action", "popup_menu" );\n        m.put( "menu", "task" );\n        m.put( "ref", t.taskId() );\n        m.put( "items", items );\n        m.put( "x", t.x() );\n        m.put( "y", t.y() );\n        host.send( m );\n    }\n\n    /** Commands a window: close, kill, minimize, restore, maximize, snap_left, snap_right, activate. */\n    public void taskCommand(int taskId, String command) { taskCommand( taskId, command, Map.of() ); }\n\n    /** With arguments: above/sticky {@code on}, to_workspace {@code workspace}, move_by {@code dx, dy}, resize_by {@code dw, dh}. */\n    public void taskCommand(int taskId, String command, Map<String, Object> args) {\n        Map<String, Object> m = new LinkedHashMap<>();\n        m.put( "action", "task_command" );\n        m.put( "task_id", taskId );\n        m.put( "command", command );\n        m.putAll( args );\n        host.send( m );\n    }\n\n    /** Events from the taskbar QML that the host does not handle itself, e.g. {@code host.send("launch", {id: "xterm"})} (name and value). */\n    public void onShellQmlEvent(BiConsumer<String, Object> handler) { this.onShellQmlEventHandler = handler; }\n\n    /** A start menu item was chosen (the item\'s {@code id}). */')

patch('hostui-dispatch', '../../java/src/qonduit/client/HostUi.java',
      '        if (!event.equals( "menu_action" )) return false;\n        onMenuAction.accept( String.valueOf( m.get( "id" ) ) );\n        return true;\n    }',
      '        if (event.equals( "shell_qml_event" )) {\n            onShellQmlEventHandler.accept( String.valueOf( m.get( "name" ) ), m.get( "value" ) );\n            return true;\n        }\n        if (event.equals( "task_menu_request" )) {\n            if (onTaskMenu != null) {\n                onTaskMenu.accept( new TaskInfo( num( m, "task_id" ), String.valueOf( m.get( "title" ) ),\n                        Boolean.TRUE.equals( m.get( "minimized" ) ), Boolean.TRUE.equals( m.get( "maximized" ) ), Boolean.TRUE.equals( m.get( "active" ) ),\n                        Boolean.TRUE.equals( m.get( "above" ) ), Boolean.TRUE.equals( m.get( "sticky" ) ), String.valueOf( m.get( "owner" ) ),\n                        m.get( "xid" ) instanceof Number x ? x.longValue() : null, m.get( "workspace" ) instanceof Number w ? w.intValue() : null,\n                        num( m, "x" ), num( m, "y" ) ) );\n            }\n            return true;\n        }\n        if (!event.equals( "menu_action" )) return false;\n        String id = String.valueOf( m.get( "id" ) );\n        if ("task".equals( m.get( "menu" ) )) onTaskMenuAction.accept( num( m, "ref" ), id );   // the window menu shares the event with the Start menu\n        else onMenuAction.accept( id );\n        return true;\n    }\n\n    private static int num(Map<String, Object> m, String key) { return m.get( key ) instanceof Number n ? n.intValue() : 0; }')

patch('wmpolicy-return-simple', 'src/pkdesktop/app/WmPolicy.java',
      '    static void start(HostClient host) {\n        start( host, null, Map.of() );\n    }',
      '    static WmPolicy start(HostClient host) {\n        return start( host, null, Map.of() );\n    }')

patch('wmpolicy-return-and-modal', 'src/pkdesktop/app/WmPolicy.java',
      '    static void start(HostClient host, String extraKeys, Map<String, java.util.function.Consumer<String>> custom) {\n        try {\n            WmPolicy p = new WmPolicy( host, custom );\n            boolean base = p.load( "keys.xml" );\n            boolean extra = extraKeys != null && p.load( extraKeys );\n            if (base || extra) p.run();\n        } catch (Exception ex) {\n            System.err.println( "Reading the window management settings failed (spec/keys.xml): " + ex );\n        }\n    }',
      '    static WmPolicy start(HostClient host, String extraKeys, Map<String, java.util.function.Consumer<String>> custom) {\n        try {\n            WmPolicy p = new WmPolicy( host, custom );\n            boolean base = p.load( "keys.xml" );\n            boolean extra = extraKeys != null && p.load( extraKeys );\n            if (base || extra) {\n                p.run();\n                return p;\n            }\n        } catch (Exception ex) {\n            System.err.println( "Reading the window management settings failed (spec/keys.xml): " + ex );\n        }\n        return null;\n    }\n\n    // --- modal key modes (used by the window menu\'s Move and Resize) ---\n\n    private volatile java.util.function.Consumer<String> modalHandler;\n\n    /** Replaces all hotkeys with {@code keys} until {@link #leaveMode()}; presses go to {@code handler} instead of the normal bindings. */\n    synchronized void enterMode(Map<String, String> keys, java.util.function.Consumer<String> handler) {\n        modalHandler = handler;\n        wm.setKeys( keys );\n    }\n\n    /** Restores the normal hotkeys. */\n    synchronized void leaveMode() {\n        if (modalHandler == null) return;\n        modalHandler = null;\n        wm.setKeys( normalKeys() );\n    }\n\n    private Map<String, String> normalKeys() {\n        Map<String, String> keys = new LinkedHashMap<>();\n        bindings.forEach( (id, b) -> keys.put( id, b.combo() ) );\n        return keys;\n    }')

patch('wmpolicy-run-keys', 'src/pkdesktop/app/WmPolicy.java',
      '        Map<String, String> keys = new LinkedHashMap<>();\n        bindings.forEach( (id, b) -> keys.put( id, b.combo() ) );\n        wm.setWorkspaces( count, names );\n        wm.setKeys( keys );',
      '        wm.setWorkspaces( count, names );\n        wm.setKeys( normalKeys() );')

patch('wmpolicy-onkey', 'src/pkdesktop/app/WmPolicy.java',
      '    private void onKey(String id) {\n        Binding b = bindings.get( id );',
      '    private void onKey(String id) {\n        java.util.function.Consumer<String> modal = modalHandler;\n        if (modal != null) {                      // a mode (move/resize) is active: it gets every key\n            modal.accept( id );\n            return;\n        }\n        Binding b = bindings.get( id );')

patch('session-policy', 'src/pkdesktop/app/SessionModule.java',
      '        WmPolicy.start( host, "keys-session.xml", Map.of( "session", this::sessionAction ) );',
      '        WmPolicy policy = WmPolicy.start( host, "keys-session.xml", Map.of( "session", this::sessionAction ) );\n        TaskMenu.install( host, dialogs, texts, policy );')

patch('session-panel', 'src/pkdesktop/app/SessionModule.java',
      '        refreshStartMenu();\n        if (autostart && !"0".equals( env.get( "PKSESSION_AUTOSTART" ) )) {',
      '        refreshStartMenu();\n        panel = new PanelWidgets( host, env, settings, () -> {\n            synchronized (SessionModule.this) {\n                return installed;\n            }\n        } );\n        panel.start();\n        if (autostart && !"0".equals( env.get( "PKSESSION_AUTOSTART" ) )) {')

patch('session-field', 'src/pkdesktop/app/SessionModule.java',
      '    private DirWatcher appWatcher;',
      '    private DirWatcher appWatcher;\n    private PanelWidgets panel;')

patch('session-stop', 'src/pkdesktop/app/SessionModule.java',
      '        if (appWatcher != null) appWatcher.close();\n    }',
      '        if (appWatcher != null) appWatcher.close();\n        if (panel != null) panel.stop();\n    }')

# ---- optional exercise of the "Power" chapter: a Hibernate entry
patch('hibernate-action', 'src/pkdesktop/app/SessionTools.java',
      '''            Map.entry( "suspend", List.of( c( "systemctl", "suspend" ), c( "loginctl", "suspend" ) ) ),''',
      '''            Map.entry( "suspend", List.of( c( "systemctl", "suspend" ), c( "loginctl", "suspend" ) ) ),
            Map.entry( "hibernate", List.of( c( "systemctl", "hibernate" ), c( "loginctl", "hibernate" ) ) ),''')

patch('hibernate-menu', 'src/pkdesktop/app/SessionModule.java',
      '''        menu.add( Menu.withIcon( Menu.item( "power:suspend", texts.text( "session.suspend" ) ), "theme:system-suspend" ) );''',
      '''        menu.add( Menu.withIcon( Menu.item( "power:suspend", texts.text( "session.suspend" ) ), "theme:system-suspend" ) );
        menu.add( Menu.withIcon( Menu.item( "power:hibernate", texts.text( "session.hibernate" ) ), "theme:system-suspend-hibernate" ) );''')

patch('hibernate-case', 'src/pkdesktop/app/SessionModule.java',
      '''            case "lock", "suspend" -> report( SessionTools.perform( action, launchEnv( env ) ) );''',
      '''            case "lock", "suspend", "hibernate" -> report( SessionTools.perform( action, launchEnv( env ) ) );''')


# New files: (path inside code/, path inside the project)
NEW_FILES = [
    ("java/TaskMenu.java", "src/pkdesktop/app/TaskMenu.java"),
    ("java/IconData.java", "src/pkdesktop/app/IconData.java"),
    ("java/PanelWidgets.java", "src/pkdesktop/app/PanelWidgets.java"),
]

# User spec files live in ~/.config/pkdesktop/spec (copy of spec/ with edits), not in the project
SCREENS_ADD = open(__import__("os").path.join(__import__("os").path.dirname(__file__), "spec", "screens-add.xml"), encoding="utf-8").read()

QML_PATCHES = []

def qml_patch(name, old, new):
    QML_PATCHES.append({"name": name, "file": "~/.config/pkdesktop/spec/qml/taskbar.qml", "old": old, "new": new})

qml_patch('taskbar-launchers',
      '        Row {\n            visible: d.flags.windows && workspaces.count > 1',
      '        // Quick-launch buttons. The module sends d.launchers = [{id, name, icon}] (icon: a data: URL, or "" to show the first letters of the name)\n        Row {\n            spacing: 2\n            visible: d.launchers !== undefined && d.launchers.length > 0\n            Repeater {\n                model: d.launchers ? d.launchers : []\n                delegate: Flat {\n                    required property var modelData\n                    objectName: "launcher:" + modelData.id\n                    tip: modelData.name\n                    leftPadding: 8\n                    rightPadding: 8\n                    text: modelData.icon === "" ? modelData.name.substring(0, 2) : ""\n                    onClicked: host.send("launch", { id: modelData.id })   // the host does not know this event: it forwards it to the module\n                    Image {\n                        visible: modelData.icon !== ""\n                        source: modelData.icon\n                        width: 22\n                        height: 22\n                        anchors.centerIn: parent\n                        smooth: true\n                    }\n                }\n            }\n        }\n\n        Row {\n            visible: d.flags.windows && workspaces.count > 1')

qml_patch('taskbar-widgets',
      '        Column {\n            visible: d.flags.clock',
      '        // Battery and volume: the module sends d.battery = {present, percent, charging} and d.volume = {available, percent, muted}\n        Text {\n            objectName: "battery"\n            visible: d.battery !== undefined && d.battery.present === true\n            text: (d.battery && d.battery.charging ? "Charging " : "Bat ") + (d.battery ? d.battery.percent : 0) + "%"\n            color: d.battery && d.battery.percent <= 15 && !d.battery.charging ? c.notice : c.taskbar_text\n            font.pixelSize: 13\n            Layout.alignment: Qt.AlignVCenter\n        }\n        Text {\n            objectName: "volume"\n            visible: d.volume !== undefined && d.volume.available === true\n            text: d.volume ? (d.volume.muted ? "Vol muted" : "Vol " + d.volume.percent + "%") : ""\n            color: c.taskbar_text\n            font.pixelSize: 13\n            Layout.alignment: Qt.AlignVCenter\n            function mute() { host.send("volume", { action: "mute" }) }   // tests call these\n            function up() { host.send("volume", { action: "up" }) }\n            MouseArea {\n                anchors.fill: parent\n                acceptedButtons: Qt.LeftButton\n                onClicked: parent.mute()                                   // click = mute/unmute\n                onWheel: function (w) { host.send("volume", { action: w.angleDelta.y > 0 ? "up" : "down" }) }\n            }\n        }\n\n        Column {\n            visible: d.flags.clock')

