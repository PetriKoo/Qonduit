"""Edits of existing project files, per stage: STAGE_PATCHES[n] is a list of patches applied (in order) before stages n and later are compiled."""
STAGE_PATCHES = {1: [], 2: [], 3: [], 4: [], 5: [], 6: [], 7: []}

def patch(stage, name, file, old, new):
    STAGE_PATCHES[stage].append({"name": name, "file": file, "old": old, "new": new})

patch(1, "launcher-studio-import", "src/pkdesktop/PKDesktop.java",
      "import pkdesktop.app.SessionModule;\n",
      "import pkdesktop.app.SessionModule;\nimport qonduit.studio.Studio;\n")
patch(1, "launcher-studio-flag", "src/pkdesktop/PKDesktop.java",
      '        boolean session = moduleArgs.remove( "--session" );\n',
      '        boolean session = moduleArgs.remove( "--session" );\n        boolean studio = moduleArgs.remove( "--studio" );\n')
patch(1, "launcher-studio-run", "src/pkdesktop/PKDesktop.java",
      "            if (session) SessionModule.run( moduleArgs.toArray( new String[0] ) );\n",
      "            if (studio) Studio.run( moduleArgs.toArray( new String[0] ) );\n            else if (session) SessionModule.run( moduleArgs.toArray( new String[0] ) );\n")

# stage 2: the module needs to hear the events that the host does not handle itself (the library gets one method)
patch(2, "hostui-event-import", "qonduit/java/src/qonduit/client/HostUi.java",
      "import java.util.function.Consumer;\n",
      "import java.util.function.BiConsumer;\nimport java.util.function.Consumer;\n")
patch(2, "hostui-event-method", "qonduit/java/src/qonduit/client/HostUi.java",
      "    /** Käynnistä-valikon kohta valittu (kohdan {@code id}). */",
      """    private BiConsumer<String, Object> onShellQmlEvent = (name, value) -> { };

    /** An event from the QML of the taskbar that the host does not handle itself, e.g. {@code host.send("palette")}: its name and value. */
    public void onShellQmlEvent(BiConsumer<String, Object> handler) { this.onShellQmlEvent = handler; }

    /** Käynnistä-valikon kohta valittu (kohdan {@code id}). */""")
patch(2, "hostui-event-dispatch", "qonduit/java/src/qonduit/client/HostUi.java",
      '        if (!event.equals( "menu_action" )) return false;\n',
      '        if (event.equals( "shell_qml_event" )) {\n            onShellQmlEvent.accept( String.valueOf( m.get( "name" ) ), m.get( "value" ) );\n            return true;\n        }\n        if (!event.equals( "menu_action" )) return false;\n')
