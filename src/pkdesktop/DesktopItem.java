package pkdesktop;

import java.awt.Point;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Työpöydän olio: nimi, tyyppi ja nimetyt kentät. Ikoni vain esittää tätä oliota.
 *
 * @author petri
 */
public class DesktopItem {

    private String name;
    private final ItemType type;
    private final Map<String, String> properties = new LinkedHashMap<>();
    // Ikonin paikka säiliössään; null = automaattinen asettelu
    private Point location;

    public DesktopItem(String name, ItemType type) {
        this.name = name;
        this.type = type;
        for (String field : type.getFields()) {
            properties.put( field, "" );
        }
    }

    public String getName() { return name; }

    /** Vaihtaa nimen. Käytä {@link Renaming#itemName}illa tarkistettua nimeä. */
    public void setName(String name) { this.name = name; }

    public ItemType getType() { return type; }

    /** Olion kentät. Palautettu kartta on elävä: muutokset tulevat suoraan olioon. */
    public Map<String, String> getProperties() { return properties; }

    /**
     * Olion oma kuvake: tyypin kuvakekentän arvo trimmattuna (tiedostonimi tai polku), tai tyhjä, jos tyypillä ei ole kuvakekenttää tai
     * kenttä on tyhjä. Tiedoston löytäminen ja lukeminen kuuluu käyttöliittymälle (SPEC.md 4.6).
     */
    public String getIconName() {
        String field = type.getIconField();
        if (field.isEmpty()) return "";
        String v = properties.get( field );
        return v == null ? "" : v.trim();
    }

    public Point getLocation() { return location == null ? null : new Point( location ); }

    public void setLocation(Point location) { this.location = location == null ? null : new Point( location ); }

    /** Kopio, jolla on samat kenttäarvot mutta oma paikka. Paikka jää asettamatta. */
    public DesktopItem copy() {
        DesktopItem c = new DesktopItem( name, type );
        c.properties.clear();
        c.properties.putAll( properties );
        return c;
    }
}
