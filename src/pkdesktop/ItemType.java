package pkdesktop;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;

/**
 * Olion tyyppi (esim. henkilö, tuote, tilaus), joka on määritelty spec/types.xml-tiedostossa: ikonin nimi,
 * oletuskentät, onko olio säiliö (ja mitä se hyväksyy), yhteenveto, pudotuskysymykset ja toiminto.
 * Tämä on pelkkää tietoa; käyttöliittymä (Qonduit) piirtää ja kysyy.
 *
 * @author petri
 */
public final class ItemType {

    private static final Map<String, ItemType> REGISTRY = new LinkedHashMap<>();

    /** Valikon kohta tyypin määrittelystä (types.xml): {@code item}, {@code separator} tai {@code header}. */
    public record MenuItem(String kind, String id, String label) { }

    private final String id;
    private final String iconFile;
    private final boolean container;
    private final Set<ItemType> accepted = new LinkedHashSet<>();
    private final List<String> fields = new ArrayList<>();
    private final java.util.Map<String, String> fieldKinds = new java.util.HashMap<>();   // kentän laji (oletus text)
    private String iconField = "";   // kenttä, jonka arvo on olion oma kuvake (tyhjä = ei)
    private final Set<String> ruleFields = new LinkedHashSet<>();   // kentät, joihin tyypin säännöt viittaavat
    private Function<DesktopContainer, String> summary;
    private List<DropPrompts.Ask> dropAsks = List.of();
    private String actionKind = "";
    private List<MenuItem> menu;   // null = isännän oletusvalikko (Avaa, Poista)
    private List<MenuItem> backgroundMenu = List.of();

    private ItemType(String id, String iconFile, boolean container, ItemType... accepts) {
        this.id = id;
        this.iconFile = iconFile;
        this.container = container;
        Collections.addAll( accepted, accepts );
    }

    /** Tavallinen olio (tiedoston kaltainen). */
    public static ItemType of(String id, String iconFile) {
        return new ItemType( id, iconFile, false );
    }

    /** Säiliö (kansion kaltainen). Ilman tyyppejä se hyväksyy kaiken. */
    public static ItemType container(String id, String iconFile, ItemType... accepts) {
        return new ItemType( id, iconFile, true, accepts );
    }

    /** Lisää hyväksyttyjä tyyppejä (säiliölle). */
    public ItemType accepts(ItemType... types) {
        Collections.addAll( accepted, types );
        return this;
    }

    /** Oletuskentät, jotka uudelle oliolle luodaan tyhjinä. */
    public ItemType fields(String... names) {
        Collections.addAll( fields, names );
        return this;
    }

    /** Oletuskenttä lajilla ({@link FieldKinds}: text, number tai multiline). */
    public ItemType field(String name, String kind) {
        if (!FieldKinds.isKind( kind )) throw new IllegalArgumentException( "Tuntematon kentän laji '" + kind + "' (kenttä " + name + ")" );
        if (!fields.contains( name )) fields.add( name );
        if (!kind.equals( FieldKinds.TEXT )) fieldKinds.put( name, kind );
        return this;
    }

    /** Kentän laji: kuvakenttä on {@code image}, muuten {@code <field kind>} tai {@code text}. */
    public String getFieldKind(String name) {
        if (name.equals( iconField ) && !iconField.isEmpty()) return FieldKinds.IMAGE;
        return fieldKinds.getOrDefault( name, FieldKinds.TEXT );
    }

    /** Kuvakenttä (SPEC.md 4.6): kentän arvo on olion oma kuvake. Kenttä lisätään myös oletuskentäksi. */
    public ItemType iconField(String name) {
        iconField = name;
        if (!fields.contains( name )) fields.add( name );
        return this;
    }

    /** Kuvakekentän nimi tai tyhjä, jos tyypillä ei ole sitä. */
    public String getIconField() { return iconField; }

    /** Kentät, joihin yhteenveto viittaa; ne kuuluvat tyypin määrittelyyn eikä niitä voi nimetä uudelleen. */
    public ItemType ruleFields(java.util.Collection<String> names) {
        ruleFields.addAll( names );
        return this;
    }

    public Set<String> getRuleFields() { return Collections.unmodifiableSet( ruleFields ); }

    /** Yhteenveto, jonka säiliön ikkuna näyttää sisällöstään (vain säiliötyypeille). */
    public ItemType summary(Function<DesktopContainer, String> summary) {
        this.summary = summary;
        return this;
    }

    /** Pudotuskoukun kysymykset (SPEC.md 4.4): ajetaan ennen kuin olio lisätään säiliöön. */
    public ItemType dropAsks(List<DropPrompts.Ask> asks) {
        this.dropAsks = List.copyOf( asks );
        return this;
    }

    /** Toiminnon nimi (esim. count-report), jonka käyttöliittymä toteuttaa (SPEC.md 4.5). */
    public ItemType actionKind(String kind) {
        this.actionKind = kind;
        return this;
    }

    /** Ikonin oikean painikkeen valikko (korvaa isännän oletuksen). */
    public ItemType menu(List<MenuItem> items) {
        this.menu = List.copyOf( items );
        return this;
    }

    /** Säiliön tyhjän kohdan valikon omat kohdat. */
    public ItemType backgroundMenu(List<MenuItem> items) {
        this.backgroundMenu = List.copyOf( items );
        return this;
    }

    /** Lisää tyypin rekisteriin, josta sitä voi luoda ja jonka kautta tallennus löytää sen. */
    public ItemType register() {
        REGISTRY.put( id, this );
        return this;
    }

    public static ItemType byId(String id) { return REGISTRY.get( id ); }

    public static List<ItemType> all() { return List.copyOf( REGISTRY.values() ); }

    public String getId() { return id; }

    /** Ikonin tiedostonimi spec/icons-kansiossa (tyhjä = ei kuvaa). */
    public String getIconFile() { return iconFile; }

    public boolean isContainer() { return container; }

    public Set<ItemType> getAccepted() { return Collections.unmodifiableSet( accepted ); }

    public List<String> getFields() { return Collections.unmodifiableList( fields ); }

    public Function<DesktopContainer, String> getSummary() { return summary; }

    public List<DropPrompts.Ask> getDropAsks() { return dropAsks; }

    /** Toiminnon nimi tai tyhjä, jos tyypillä ei ole toimintoa. */
    public String getActionKind() { return actionKind; }

    /** Ikonin valikko tai null, jos tyyppi käyttää oletusta. */
    public List<MenuItem> getMenu() { return menu; }

    public List<MenuItem> getBackgroundMenu() { return backgroundMenu; }

    public DesktopItem create(String name) {
        return container ? new DesktopContainer( name, this ) : new DesktopItem( name, this );
    }

    @Override
    public String toString() { return id; }
}
