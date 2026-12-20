package pkdesktop;

import java.io.InputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;

/**
 * Reads the type definitions (spec/types.xml) into the type registry. The program has no hard-coded types.
 *
 * @author petri
 */
public final class TypeLoader {

    /** The type of the desktop's root container: accepts everything, not in the registry. */
    public static final ItemType ROOT = ItemType.container( "desktop", "" );

    private TypeLoader() { }

    /** The element's direct children with the given name. */
    static List<Element> children(Element parent, String tag) {
        List<Element> list = new ArrayList<>();
        for (Node n = parent.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (n instanceof Element e && e.getTagName().equals( tag )) list.add( e );
        }
        return list;
    }

    // <menu>/<background-menu>: item (id, label), separator, header (label)
    private static List<ItemType.MenuItem> menuItems(Element menu, String typeId) {
        List<ItemType.MenuItem> items = new ArrayList<>();
        for (Node n = menu.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (!(n instanceof Element e)) continue;
            switch (e.getTagName()) {
                case "separator" -> items.add( new ItemType.MenuItem( "separator", "", "" ) );
                case "header" -> items.add( new ItemType.MenuItem( "header", "", requireAttr( e, "label", typeId ) ) );
                case "item" -> items.add( new ItemType.MenuItem( "item", requireAttr( e, "id", typeId ), requireAttr( e, "label", typeId ) ) );
                default -> throw new IllegalArgumentException( "Unknown menu part '" + e.getTagName() + "' in the type " + typeId );
            }
        }
        return items;
    }

    private static String requireAttr(Element e, String name, String typeId) {
        if (!e.hasAttribute( name ) || e.getAttribute( name ).isBlank()) {
            throw new IllegalArgumentException( "The menu part <" + e.getTagName() + "> is missing " + name + " (type " + typeId + ")" );
        }
        return e.getAttribute( name );
    }

    public static void load() throws Exception {
        Document doc;
        try (InputStream in = SpecFiles.open( "types.xml" )) {
            doc = SpecFiles.parseXml( in );
        }
        Map<ItemType, String> acceptsByType = new LinkedHashMap<>();

        for (Element t : children( doc.getDocumentElement(), "type" )) {
            String id = t.getAttribute( "id" );
            if (id.isBlank() || ItemType.byId( id ) != null) {
                throw new IllegalArgumentException( "Missing or duplicate type id: '" + id + "'" );
            }
            boolean container = "true".equals( t.getAttribute( "container" ) );
            ItemType type = container ? ItemType.container( id, t.getAttribute( "icon" ) )
                                      : ItemType.of( id, t.getAttribute( "icon" ) );
            type.formerly( t.getAttribute( "formerly" ) );
            for (Element f : children( t, "field" )) {
                type.field( f.getAttribute( "name" ), f.hasAttribute( "kind" ) ? f.getAttribute( "kind" ) : FieldKinds.TEXT );
                type.formerField( f.getAttribute( "formerly" ), f.getAttribute( "name" ) );
            }
            List<Element> iconFields = children( t, "icon-field" );
            if (iconFields.size() > 1) throw new IllegalArgumentException( "The type " + id + " has several icon-field entries" );
            for (Element f : iconFields) {
                if (f.getAttribute( "name" ).isBlank()) throw new IllegalArgumentException( "icon-field needs a name (type " + id + ")" );
                type.iconField( f.getAttribute( "name" ) );
                type.formerField( f.getAttribute( "formerly" ), f.getAttribute( "name" ) );
            }

            if (container) {
                for (Element s : children( t, "summary" )) {
                    SummarySpec spec = SummarySpec.parse( s );
                    type.summary( spec::evaluate );
                    type.ruleFields( spec.fieldNames() );
                }
                for (Element d : children( t, "on-drop" )) type.dropAsks( DropPrompts.parseAsks( d ) );
                acceptsByType.put( type, t.getAttribute( "accepts" ) );
            } else {
                for (Element a : children( t, "action" )) {
                    String kind = a.getAttribute( "kind" );
                    if (!Actions.isKnown( kind )) throw new IllegalArgumentException( "Unknown action: " + kind );
                    type.actionKind( kind );
                }
            }
            for (Element m : children( t, "menu" )) type.menu( menuItems( m, id ) );
            for (Element m : children( t, "background-menu" )) {
                if (!container) throw new IllegalArgumentException( "background-menu needs a container type: " + id );
                type.backgroundMenu( menuItems( m, id ) );
            }
            type.register();
        }

        // The accepted types are resolved only when all types have been read
        for (Map.Entry<ItemType, String> e : acceptsByType.entrySet()) {
            for (String ref : e.getValue().split( "," )) {
                if (ref.isBlank()) continue;
                ItemType accepted = ItemType.byId( ref.trim() );
                if (accepted == null) {
                    throw new IllegalArgumentException( "The type '" + e.getKey().getId() + "' accepts an unknown type '" + ref.trim() + "'" );
                }
                e.getKey().accepts( accepted );
            }
        }
    }
}
