package pkdesktop.app;

import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import pkdesktop.SpecFiles;
import qonduit.client.Menu;

/**
 * Reads PKDesktop's menus from the definition folder (spec/menus.xml) and builds the host's menu format from them.
 * Start menu entries can be only for a logged-in user ({@code session="required"}), and {@code {user}}
 * is replaced with the user's name.
 *
 * @author petri
 */
final class MenuSettings {

    private final Element startMenu;
    private final Element desktopMenu;
    private final List<Launchers.Launcher> launchers;

    private MenuSettings(Element startMenu, Element desktopMenu, List<Launchers.Launcher> launchers) {
        this.startMenu = startMenu;
        this.desktopMenu = desktopMenu;
        this.launchers = launchers;
    }

    /** Loads the menus; null if the file does not exist or is invalid. */
    static MenuSettings load() {
        try {
            if (SpecFiles.url( "menus.xml" ) == null) return null;
            Document doc;
            try (InputStream in = SpecFiles.open( "menus.xml" )) {
                doc = SpecFiles.parseXml( in );
            }
            Element start = null;
            Element desktop = null;
            for (Node n = doc.getDocumentElement().getFirstChild(); n != null; n = n.getNextSibling()) {
                if (n instanceof Element e && e.getTagName().equals( "start-menu" )) start = e;
                if (n instanceof Element e && e.getTagName().equals( "desktop-menu" )) desktop = e;
            }
            return new MenuSettings( start, desktop, Launchers.load() );
        } catch (Exception ex) {
            System.err.println( "Reading the menus failed (spec/menus.xml): " + ex );
            return null;
        }
    }

    List<Launchers.Launcher> launchers() { return launchers; }

    /** The Start menu; {@code user} is null when nobody is logged in. */
    List<Map<String, Object>> startMenu(String user) {
        return startMenu == null ? List.of() : build( startMenu, user );
    }

    List<Map<String, Object>> desktopMenu(String user) {
        return desktopMenu == null ? List.of() : build( desktopMenu, user );
    }

    private List<Map<String, Object>> build(Element parent, String user) {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Node n = parent.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (!(n instanceof Element e)) continue;
            if ("required".equals( e.getAttribute( "session" ) ) && user == null) continue;   // only for a logged-in user
            String label = e.getAttribute( "label" ).replace( "{user}", user == null ? "" : user );
            switch (e.getTagName()) {
                case "header" -> out.add( Menu.header( label ) );
                case "separator" -> out.add( Menu.separator() );
                case "item" -> out.add( e.hasAttribute( "action" ) ? Menu.action( e.getAttribute( "action" ), label )
                                                                    : Menu.item( e.getAttribute( "id" ), label ) );
                case "submenu" -> out.add( Menu.submenu( label, build( e, user ) ) );
                case "launchers" -> {
                    for (int i = 0; i < launchers.size(); i++) out.add( Menu.item( "launch:" + i, launchers.get( i ).name() ) );
                }
                default -> System.err.println( "Unknown menu part: " + e.getTagName() );
            }
        }
        return tidy( out );
    }

    // Removes needless separators (at the start, at the end and consecutive ones) that conditional entries can leave
    private static List<Map<String, Object>> tidy(List<Map<String, Object>> in) {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Map<String, Object> m : in) {
            boolean sep = "separator".equals( m.get( "type" ) );
            if (sep && (out.isEmpty() || "separator".equals( out.get( out.size() - 1 ).get( "type" ) ))) continue;
            out.add( m );
        }
        while (!out.isEmpty() && "separator".equals( out.get( out.size() - 1 ).get( "type" ) )) out.remove( out.size() - 1 );
        return out;
    }

    /** A type's menu in the host's format. */
    static List<Map<String, Object>> typeMenu(List<pkdesktop.ItemType.MenuItem> items) {
        List<Map<String, Object>> out = new ArrayList<>();
        for (pkdesktop.ItemType.MenuItem i : items) {
            switch (i.kind()) {
                case "separator" -> out.add( Menu.separator() );
                case "header" -> out.add( Menu.header( i.label() ) );
                default -> out.add( Menu.item( i.id(), i.label() ) );
            }
        }
        return out;
    }

}
