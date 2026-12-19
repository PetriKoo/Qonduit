package qonduit.demo;

import java.io.IOException;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import pkdesktop.Numbers;
import qonduit.client.DesktopApi;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * PKDesktopin oliotyöpöytä Javalla isännän päällä: ryhmä + henkilö (kysyy roolin) sekä tilaus + tuote
 * (kysyy määrän ja laskee yhteenvedon). Isäntä piirtää ikonit ja hoitaa raahauksen; tämä moduuli omistaa
 * tiedot ja säännöt. Tiedot ovat vain muistissa (tallennus kuuluisi moduulille).
 * Suorita isännän ollessa käynnissä: {@code java -cp dist/PKDesktop.jar pkdesktop.demo.ObjectDesktopDemo}
 *
 * @author petri
 */
public class ObjectDesktopDemo {

    /** Moduulin oma tietomalli. */
    private static final class Node {
        final String id;
        final String type;
        final String name;
        String parent;
        Integer x;
        Integer y;
        final Map<String, String> props = new LinkedHashMap<>();

        Node(String id, String type, String name, String parent) {
            this.id = id;
            this.type = type;
            this.name = name;
            this.parent = parent;
        }
    }

    private final HostClient host;
    private final DesktopApi desk;
    private final Map<String, Node> nodes = new LinkedHashMap<>();
    private int counter = 1;

    private ObjectDesktopDemo(HostClient host) {
        this.host = host;
        this.desk = host.desktop();
    }

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "Oliotyöpöytä" )) {
            ObjectDesktopDemo app = new ObjectDesktopDemo( host );
            app.start();
            host.run();
        }
    }

    // --- käynnistys ---

    private void start() {
        desk.type( "henkilö" ).icon( "user.png" ).creatable().define();
        desk.type( "ryhmä" ).icon( "group.png" ).container().accepts( "henkilö" ).creatable().define();
        desk.type( "tuote" ).icon( "subprogram.png" ).creatable().define();
        desk.type( "tilaus" ).icon( "group.png" ).container().accepts( "tuote" ).creatable().define();

        Node users = create( "ryhmä", "users", DesktopApi.DESKTOP, null, null );
        Node petri = create( "henkilö", "Petri", DesktopApi.DESKTOP, null, null );
        create( "henkilö", "Matti", users.id, null, null );
        create( "tilaus", "Tilaus 1", DesktopApi.DESKTOP, null, null );
        create( "tuote", "Kahvi", DesktopApi.DESKTOP, null, null ).props.put( "Hinta", "4,50" );
        create( "tuote", "Tee", DesktopApi.DESKTOP, null, null ).props.put( "Hinta", "3,20" );
        petri.props.put( "Sähköposti", "petri@example.com" );
        refreshAll();

        desk.onOpen( this::openDetails );
        desk.onDrop( this::handleDrop );
        desk.onDeleteRequest( this::handleDelete );
        desk.onCreateRequest( r -> {
            Node n = create( r.type(), r.name(), r.parentId(), r.x(), r.y() );
            refreshStatus( n.parent );
        } );
    }

    // --- tietomalli ---

    /** Luo olion sekä muistiin että isäntään. */
    private Node create(String type, String name, String parent, Integer x, Integer y) {
        Node n = new Node( "n" + counter++, type, name, parent );
        n.x = x;
        n.y = y;
        switch (type) {
            case "henkilö" -> { n.props.put( "Sähköposti", "" ); n.props.put( "Rooli", "" ); }
            case "tuote" -> { n.props.put( "Hinta", "0" ); n.props.put( "Määrä", "1" ); }
            default -> { }
        }
        nodes.put( n.id, n );
        desk.add( n.id, parent, type, name, x, y );
        return n;
    }

    private boolean isContainer(Node n) { return n.type.equals( "ryhmä" ) || n.type.equals( "tilaus" ); }

    private boolean accepts(String targetId, Node item) {
        if (targetId.equals( DesktopApi.DESKTOP )) return true;
        Node target = nodes.get( targetId );
        if (target == null) return false;
        return switch (target.type) {
            case "ryhmä" -> item.type.equals( "henkilö" );
            case "tilaus" -> item.type.equals( "tuote" );
            default -> false;
        };
    }

    private List<Node> childrenOf(String id) {
        List<Node> list = new ArrayList<>();
        for (Node n : nodes.values()) if (n.parent.equals( id )) list.add( n );
        return list;
    }

    private void refreshAll() {
        for (Node n : nodes.values()) if (isContainer( n )) refreshStatus( n.id );
    }

    /** Säiliön tilarivi: ryhmän jäsenmäärä tai tilauksen yhteenveto (hinta kertaa määrä). */
    private void refreshStatus(String id) {
        Node n = nodes.get( id );
        if (n == null || !isContainer( n )) return;
        List<Node> kids = childrenOf( id );
        if (n.type.equals( "ryhmä" )) {
            desk.status( id, "Jäseniä: " + kids.size() );
            return;
        }
        BigDecimal total = BigDecimal.ZERO;
        BigDecimal qtySum = BigDecimal.ZERO;
        int incomplete = 0;
        for (Node k : kids) {
            BigDecimal price = Numbers.parse( k.props.get( "Hinta" ) );
            String qtyText = k.props.getOrDefault( "Määrä", "" );
            BigDecimal qty = qtyText.isBlank() ? BigDecimal.ONE : Numbers.parse( qtyText );   // tyhjä määrä = 1
            if (price == null || qty == null) { incomplete++; continue; }
            qtySum = qtySum.add( qty );
            total = total.add( price.multiply( qty ) );
        }
        String text = "Tuotteita: " + Numbers.formatNumber( qtySum ) + "   Yhteensä: " + Numbers.formatMoney( total ) + " €";
        if (incomplete > 0) text += " (" + incomplete + " riviltä puuttuu hinta tai määrä)";
        desk.status( id, text );
    }

    // --- pudotus ---

    private void handleDrop(DesktopApi.Drop drop) {
        Node item = nodes.get( drop.itemId() );
        if (item == null || !accepts( drop.targetId(), item )) {   // moduuli tarkistaa säännöt myös itse
            drop.reject();
            return;
        }
        boolean changesContainer = !drop.targetId().equals( item.parent ) || drop.copy();
        Node target = nodes.get( drop.targetId() );
        if (changesContainer && target != null && target.type.equals( "tilaus" )) {
            askQuantity( drop, item, target );
        } else if (changesContainer && target != null && target.type.equals( "ryhmä" )) {
            askRole( drop, item, target );
        } else {
            apply( drop, item );
        }
    }

    // Tilaukseen pudotettaessa kysytään määrä (positiivinen luku); peruutus peruu pudotuksen
    private void askQuantity(DesktopApi.Drop drop, Node item, Node order) {
        String initial = item.props.getOrDefault( "Määrä", "1" );
        host.prompt( "Määrä", "Montako \"" + item.name + "\" lisätään tilaukseen \"" + order.name + "\"?", initial, answer -> {
            if (answer == null) { drop.reject(); return; }
            BigDecimal qty = Numbers.parse( answer );
            if (qty == null || qty.signum() <= 0) {
                askQuantity( drop, item, order );   // virheellinen: kysytään uudelleen
                return;
            }
            apply( drop, item, "Määrä", answer.trim() );
        } );
    }

    // Ryhmään pudotettaessa kysytään rooli (saa jäädä tyhjäksi)
    private void askRole(DesktopApi.Drop drop, Node item, Node group) {
        host.prompt( "Rooli", "Mikä on \"" + item.name + "\" rooli ryhmässä \"" + group.name + "\"?", item.props.getOrDefault( "Rooli", "" ), answer -> {
            if (answer == null) { drop.reject(); return; }
            apply( drop, item, "Rooli", answer.trim() );
        } );
    }

    private void apply(DesktopApi.Drop drop, Node item) { apply( drop, item, null, null ); }

    // Siirto tai kopio (Ctrl); tilanmuutokset lähetetään ennen drop_result-vastausta
    private void apply(DesktopApi.Drop drop, Node item, String prop, String value) {
        String oldParent = item.parent;
        String target = drop.targetId();
        if (drop.copy()) {
            Node copy = copyTree( item, target, drop.x(), drop.y() );
            if (prop != null) copy.props.put( prop, value );
        } else {
            item.parent = target;
            item.x = drop.x();
            item.y = drop.y();
            if (prop != null) item.props.put( prop, value );
            desk.move( item.id, target, drop.x(), drop.y() );
        }
        drop.accept();
        refreshStatus( oldParent );
        refreshStatus( target );
    }

    // Syväkopio: myös säiliön sisältö kopioidaan (SPEC.md 2.3)
    private Node copyTree(Node src, String parent, Integer x, Integer y) {
        Node copy = create( src.type, src.name, parent, x, y );
        copy.props.clear();
        copy.props.putAll( src.props );
        for (Node k : new ArrayList<>( childrenOf( src.id ) )) copyTree( k, copy.id, k.x, k.y );
        refreshStatus( copy.id );
        return copy;
    }

    // --- poisto ja tiedot ---

    private void handleDelete(String id) {
        Node n = nodes.get( id );
        if (n == null) return;
        host.messageBox( "Poista", "Poistetaanko \"" + n.name + "\"?", "question", List.of( "yes", "no" ), button -> {
            if (!button.equals( "yes" )) return;
            removeTree( n );
            desk.remove( id );
            refreshStatus( n.parent );
        } );
    }

    private void removeTree(Node n) {
        for (Node k : new ArrayList<>( childrenOf( n.id ) )) removeTree( k );
        nodes.remove( n.id );
    }

    // Ei-säiliön kaksoisklikkaus: kenttälomake isännän ikkunana
    private void openDetails(String id) {
        Node n = nodes.get( id );
        if (n == null) return;
        HostWindow w = host.window( "details-" + id, n.name + " (" + n.type + ")" ).size( 380, 260 );
        for (Map.Entry<String, String> e : n.props.entrySet()) {
            w.add( Ui.label( e.getKey() + ":" ) );
            w.add( Ui.textInput( e.getKey() ).text( e.getValue() ) );
        }
        w.add( Ui.spacer() );
        w.add( Ui.button( "save", "Tallenna" ) );
        w.onClick( "save", e -> {
            for (String key : n.props.keySet()) n.props.put( key, e.text( key ) );
            refreshStatus( n.parent );
            w.close();
        } );
        w.show();
    }
}
