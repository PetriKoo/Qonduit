package qonduit.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Building blocks for menus (protocol.md chapter 10): the start menu, icon menus and the menu of an empty spot on the
 * desktop. The host draws the menu, the module decides the contents and gets an event when an item is chosen.
 *
 * <pre>{@code
 * host.ui().setStartMenu(List.of(
 *     Menu.header("Petri"), Menu.separator(),
 *     Menu.item("logout", "Log out"), Menu.action("shutdown", "Shut down")));
 * }</pre>
 *
 * @author petri
 */
public final class Menu {

    private Menu() { }

    /** A selectable item; choosing it sends an event with the identifier {@code id}. */
    public static Map<String, Object> item(String id, String label) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "item" );
        m.put( "id", id );
        m.put( "label", label );
        return m;
    }

    /** An item the host performs itself; supported action: {@code shutdown} (shut down with confirmation). */
    public static Map<String, Object> action(String action, String label) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "item" );
        m.put( "action", action );
        m.put( "label", label );
        return m;
    }

    /** A non-selectable heading. */
    public static Map<String, Object> header(String label) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "header" );
        m.put( "label", label );
        return m;
    }

    public static Map<String, Object> separator() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "separator" );
        return m;
    }

    /** A submenu (not supported in empty spot menus). */
    public static Map<String, Object> submenu(String label, List<Map<String, Object>> items) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "submenu" );
        m.put( "label", label );
        m.put( "items", new ArrayList<>( items ) );
        return m;
    }

    /** A copy of the item with an icon: {@code theme:<name>} (a name in the icon theme, e.g. {@code firefox}) or {@code path:/path/image.png}. */
    public static Map<String, Object> withIcon(Map<String, Object> entry, String icon) {
        Map<String, Object> m = new LinkedHashMap<>( entry );
        if (icon != null && !icon.isBlank()) m.put( "icon", icon );
        return m;
    }

    /** A copy of the item that is shown but greyed out (not selectable). */
    public static Map<String, Object> disabled(Map<String, Object> entry) {
        Map<String, Object> m = new LinkedHashMap<>( entry );
        m.put( "enabled", false );
        return m;
    }
}
