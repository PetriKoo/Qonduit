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
 * Lukee tyyppimääritykset (spec/types.xml) tyyppirekisteriin. Ohjelmassa ei ole kovakoodattuja tyyppejä.
 *
 * @author petri
 */
public final class TypeLoader {

    /** Työpöydän juurisäiliön tyyppi: hyväksyy kaiken, ei rekisterissä. */
    public static final ItemType ROOT = ItemType.container( "desktop", "" );

    private TypeLoader() { }

    /** Elementin suorat lapset annetulla nimellä. */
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
                default -> throw new IllegalArgumentException( "Tuntematon valikon osa '" + e.getTagName() + "' tyypissä " + typeId );
            }
        }
        return items;
    }

    private static String requireAttr(Element e, String name, String typeId) {
        if (!e.hasAttribute( name ) || e.getAttribute( name ).isBlank()) {
            throw new IllegalArgumentException( "Valikon osalta <" + e.getTagName() + "> puuttuu " + name + " (tyyppi " + typeId + ")" );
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
                throw new IllegalArgumentException( "Puuttuva tai kaksinkertainen tyypin id: '" + id + "'" );
            }
            boolean container = "true".equals( t.getAttribute( "container" ) );
            ItemType type = container ? ItemType.container( id, t.getAttribute( "icon" ) )
                                      : ItemType.of( id, t.getAttribute( "icon" ) );
            for (Element f : children( t, "field" )) type.field( f.getAttribute( "name" ), f.hasAttribute( "kind" ) ? f.getAttribute( "kind" ) : FieldKinds.TEXT );
            List<Element> iconFields = children( t, "icon-field" );
            if (iconFields.size() > 1) throw new IllegalArgumentException( "Tyypillä " + id + " on useita icon-field-kohtia" );
            for (Element f : iconFields) {
                if (f.getAttribute( "name" ).isBlank()) throw new IllegalArgumentException( "icon-field vaatii nimen (tyyppi " + id + ")" );
                type.iconField( f.getAttribute( "name" ) );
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
                    if (!Actions.isKnown( kind )) throw new IllegalArgumentException( "Tuntematon toiminto: " + kind );
                    type.actionKind( kind );
                }
            }
            for (Element m : children( t, "menu" )) type.menu( menuItems( m, id ) );
            for (Element m : children( t, "background-menu" )) {
                if (!container) throw new IllegalArgumentException( "background-menu vaatii säiliötyypin: " + id );
                type.backgroundMenu( menuItems( m, id ) );
            }
            type.register();
        }

        // Hyväksytyt tyypit ratkaistaan vasta kun kaikki tyypit on luettu
        for (Map.Entry<ItemType, String> e : acceptsByType.entrySet()) {
            for (String ref : e.getValue().split( "," )) {
                if (ref.isBlank()) continue;
                ItemType accepted = ItemType.byId( ref.trim() );
                if (accepted == null) {
                    throw new IllegalArgumentException( "Tyyppi '" + e.getKey().getId() + "' hyväksyy tuntemattoman tyypin '" + ref.trim() + "'" );
                }
                e.getKey().accepts( accepted );
            }
        }
    }
}
