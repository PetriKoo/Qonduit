package pkdesktop;

import java.awt.Point;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * A desktop object: a name, a type and named fields. An icon only presents this object.
 *
 * @author petri
 */
public class DesktopItem {

    private String name;
    private final ItemType type;
    private final Map<String, String> properties = new LinkedHashMap<>();
    // The icon's position in its container; null = automatic layout
    private Point location;

    public DesktopItem(String name, ItemType type) {
        this.name = name;
        this.type = type;
        for (String field : type.getFields()) {
            properties.put( field, "" );
        }
    }

    public String getName() { return name; }

    /** Changes the name. Use a name checked with {@link Renaming#itemName}. */
    public void setName(String name) { this.name = name; }

    public ItemType getType() { return type; }

    /** The object's fields. The returned map is live: changes go straight to the object. */
    public Map<String, String> getProperties() { return properties; }

    /**
     * The object's own icon: the value of the type's icon field trimmed (a file name or a path), or empty if the type has no icon field or
     * the field is empty. Finding and reading the file belongs to the user interface (SPEC.md 4.6).
     */
    public String getIconName() {
        String field = type.getIconField();
        if (field.isEmpty()) return "";
        String v = properties.get( field );
        return v == null ? "" : v.trim();
    }

    public Point getLocation() { return location == null ? null : new Point( location ); }

    public void setLocation(Point location) { this.location = location == null ? null : new Point( location ); }

    /** A copy with the same field values but a position of its own. The position is left unset. */
    public DesktopItem copy() {
        DesktopItem c = new DesktopItem( name, type );
        c.properties.clear();
        c.properties.putAll( properties );
        return c;
    }
}
