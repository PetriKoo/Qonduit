package pkdesktop;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Olio, joka voi sisältää muita olioita (ryhmä, tilaus, kansio).
 * Hyväksyttävät tyypit tulevat säiliön tyypiltä; tyhjä joukko hyväksyy kaiken.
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

    /** Järjestää lapset annetun vertailijan mukaan (vakaa). */
    public void sortChildren(java.util.Comparator<DesktopItem> order) { children.sort( order ); }

    public boolean acceptsType(ItemType t) {
        return getType().getAccepted().isEmpty() || getType().getAccepted().contains( t );
    }

    public boolean accepts(DesktopItem item) { return acceptsType( item.getType() ); }

    /** Onko olio tämän säiliön sisällä millä tahansa syvyydellä. */
    public boolean containsDeep(DesktopItem item) {
        for (DesktopItem child : children) {
            if (child == item) return true;
            if (child instanceof DesktopContainer c && c.containsDeep( item )) return true;
        }
        return false;
    }

    /** Syväkopio: myös sisältö kopioidaan. */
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
