package pkdesktop;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * An object that can contain other objects (a group, an order, a folder).
 * The accepted types come from the container's type; an empty set accepts everything.
 *
 * @author petri
 */
public class DesktopContainer extends DesktopItem {

    private final List<DesktopItem> children = new ArrayList<>();

    public DesktopContainer(String name, ItemType type) {
        super( name, type );
    }

    public List<DesktopItem> getChildren() { return Collections.unmodifiableList( children ); }

    public void addChild(DesktopItem item) { children.add( item ); }

    public void removeChild(DesktopItem item) { children.remove( item ); }

    /** Sorts the children by the given comparator (stable). */
    public void sortChildren(java.util.Comparator<DesktopItem> order) { children.sort( order ); }

    public boolean acceptsType(ItemType t) {
        return getType().getAccepted().isEmpty() || getType().getAccepted().contains( t );
    }

    public boolean accepts(DesktopItem item) { return acceptsType( item.getType() ); }

    /** Whether the object is inside this container at any depth. */
    public boolean containsDeep(DesktopItem item) {
        for (DesktopItem child : children) {
            if (child == item) return true;
            if (child instanceof DesktopContainer c && c.containsDeep( item )) return true;
        }
        return false;
    }

    /** A deep copy: the contents are copied too. */
    @Override
    public DesktopContainer copy() {
        DesktopContainer c = new DesktopContainer( getName(), getType() );
        c.getProperties().clear();
        c.getProperties().putAll( getProperties() );
        for (DesktopItem child : children) {
            DesktopItem childCopy = child.copy();
            childCopy.setLocation( child.getLocation() );
            c.addChild( childCopy );
        }
        return c;
    }
}
