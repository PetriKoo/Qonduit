package pkdesktop.app;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import qonduit.client.HostClient;
import qonduit.client.HostUi.TaskInfo;
import qonduit.client.Menu;

/**
 * The window menu: what appears when you right-click a window's taskbar button or title bar.
 * The host only reports the click and draws the menu; this class decides what the menu contains and what each choice does.
 */
final class TaskMenu {

    private static final int STEP = 10;       // pixels per arrow key press in move/resize mode
    private static final int BIG_STEP = 50;   // ... with Shift held

    private final HostClient host;
    private final Dialogs dialogs;
    private final ScreenSettings texts;
    private final WmPolicy policy;                       // may be null (no keys.xml): then Move/Resize are left out
    private final Map<Integer, TaskInfo> shown = new HashMap<>();

    // state of the keyboard move/resize mode
    private int modeTask = -1;
    private boolean resizing;
    private int sumX, sumY;                              // total change so far, so that Esc can undo it

    private TaskMenu(HostClient host, Dialogs dialogs, ScreenSettings texts, WmPolicy policy) {
        this.host = host;
        this.dialogs = dialogs;
        this.texts = texts;
        this.policy = policy;
    }

    /** Subscribes to the host's menu requests. After this call the host no longer shows its own minimal menu. */
    static TaskMenu install(HostClient host, Dialogs dialogs, ScreenSettings texts, WmPolicy policy) {
        TaskMenu menu = new TaskMenu( host, dialogs, texts, policy );
        host.ui().onTaskMenuAction( menu::act );
        host.ui().onTaskMenu( t -> {
            menu.shown.put( t.taskId(), t );
            host.ui().popupTaskMenu( t, menu.items( t ) );
        } );
        return menu;
    }

    // --- what the menu contains ---

    private List<Map<String, Object>> items(TaskInfo t) {
        boolean free = !t.minimized() && !t.maximized();    // only a normal window can be moved or resized
        boolean x11 = "x11".equals( t.owner() );             // another program's window (not one of PKDesktop's own)
        List<Map<String, Object>> m = new ArrayList<>();
        if (t.minimized() || t.maximized()) m.add( Menu.item( "restore", texts.text( "task.restore" ) ) );
        if (!t.minimized()) m.add( Menu.item( "minimize", texts.text( "task.minimize" ) ) );
        if (!t.maximized()) m.add( Menu.item( "maximize", texts.text( "task.maximize" ) ) );
        if (policy != null) {
            m.add( enabledIf( free, Menu.item( "move", texts.text( "task.move" ) ) ) );
            m.add( enabledIf( free, Menu.item( "resize", texts.text( "task.resize" ) ) ) );
        }
        m.add( Menu.submenu( texts.text( "task.snap" ), List.of(
                Menu.item( "snap_left", texts.text( "task.snap_left" ) ),
                Menu.item( "snap_right", texts.text( "task.snap_right" ) ) ) ) );
        m.add( Menu.separator() );
        m.add( Menu.check( Menu.item( "above", texts.text( "task.above" ) ), t.above() ) );
        if (x11) {
            m.add( Menu.check( Menu.item( "sticky", texts.text( "task.sticky" ) ), t.sticky() ) );
            List<Map<String, Object>> spaces = new ArrayList<>();
            var ws = host.wm().workspaces();
            for (int i = 0; i < ws.count(); i++) {
                String name = i < ws.names().size() && !ws.names().get( i ).isBlank() ? ws.names().get( i ) : String.valueOf( i + 1 );
                spaces.add( enabledIf( !t.sticky() && i != t.workspace(), Menu.item( "ws:" + i, name ) ) );
            }
            if (spaces.size() > 1) m.add( Menu.submenu( texts.text( "task.workspace" ), spaces ) );
        }
        m.add( Menu.separator() );
        m.add( Menu.item( "close", texts.text( "task.close" ) ) );
        if (x11) m.add( Menu.item( "kill", texts.text( "task.kill" ) ) );
        return m;
    }

    private static Map<String, Object> enabledIf(boolean enabled, Map<String, Object> item) {
        return enabled ? item : Menu.disabled( item );
    }

    // --- what the choices do ---

    private void act(int taskId, String id) {
        TaskInfo t = shown.get( taskId );
        switch (id) {
            case "move" -> startMode( taskId, false );
            case "resize" -> startMode( taskId, true );
            case "above" -> host.ui().taskCommand( taskId, "above", Map.of( "on", t == null || !t.above() ) );
            case "sticky" -> host.ui().taskCommand( taskId, "sticky", Map.of( "on", t == null || !t.sticky() ) );
            case "kill" -> confirmKill( taskId, t );
            default -> {
                if (id.startsWith( "ws:" )) host.ui().taskCommand( taskId, "to_workspace", Map.of( "workspace", Integer.parseInt( id.substring( 3 ) ) ) );
                else host.ui().taskCommand( taskId, id );    // close, minimize, maximize, restore, snap_left, snap_right: same names as the host's commands
            }
        }
    }

    /** Force close loses unsaved work, so ask first. */
    private void confirmKill(int taskId, TaskInfo t) {
        String title = t == null ? "?" : t.title();
        dialogs.message( texts.text( "task.kill_title" ), texts.text( "task.kill_confirm", "name", title ), "question", List.of( "yes", "no" ), answer -> {
            if ("yes".equals( answer )) host.ui().taskCommand( taskId, "kill" );
        } );
    }

    // --- keyboard move and resize mode ---

    /**
     * While the mode is on, the arrow keys, Return and Escape are grabbed for the whole screen (the window manager must see them, because keyboard focus
     * belongs to the other program). Arrow = {@value #STEP} px, Shift+arrow = {@value #BIG_STEP} px, Return = done, Escape = undo and leave.
     */
    private synchronized void startMode(int taskId, boolean resize) {
        if (policy == null || modeTask >= 0) return;
        modeTask = taskId;
        resizing = resize;
        sumX = 0;
        sumY = 0;
        Map<String, String> keys = new java.util.LinkedHashMap<>();
        keys.put( "l", "Left" );
        keys.put( "r", "Right" );
        keys.put( "u", "Up" );
        keys.put( "d", "Down" );
        keys.put( "L", "Shift+Left" );
        keys.put( "R", "Shift+Right" );
        keys.put( "U", "Shift+Up" );
        keys.put( "D", "Shift+Down" );
        keys.put( "ok", "Return" );
        keys.put( "esc", "Escape" );
        policy.enterMode( keys, this::modeKey );
    }

    private synchronized void modeKey(String key) {
        if (modeTask < 0) return;
        switch (key) {
            case "ok" -> endMode();
            case "esc" -> {
                if (sumX != 0 || sumY != 0) step( -sumX, -sumY );
                endMode();
            }
            default -> {
                int size = Character.isUpperCase( key.charAt( 0 ) ) ? BIG_STEP : STEP;
                switch (Character.toLowerCase( key.charAt( 0 ) )) {
                    case 'l' -> step( -size, 0 );
                    case 'r' -> step( size, 0 );
                    case 'u' -> step( 0, -size );
                    default -> step( 0, size );
                }
            }
        }
    }

    private void step(int dx, int dy) {
        sumX += dx;
        sumY += dy;
        if (resizing) host.ui().taskCommand( modeTask, "resize_by", Map.of( "dw", dx, "dh", dy ) );
        else host.ui().taskCommand( modeTask, "move_by", Map.of( "dx", dx, "dy", dy ) );
    }

    private void endMode() {
        modeTask = -1;
        policy.leaveMode();
    }
}
