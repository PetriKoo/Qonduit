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
 * PKDesktop's object desktop in Java on top of the host: a group + a person (asks for the role) and an order + a product
 * (asks for the quantity and computes the summary). The host draws the icons and handles dragging; this module owns
 * the data and the rules. The data is only in memory (saving would belong to the module).
 * Run while the host is running: {@code java -cp dist/PKDesktop.jar pkdesktop.demo.ObjectDesktopDemo}
 *
 * @author petri
 */
public class ObjectDesktopDemo {

    /** The module's own data model. */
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
        try (HostClient host = HostClient.connect( "Object desktop" )) {
            ObjectDesktopDemo app = new ObjectDesktopDemo( host );
            app.start();
            host.run();
        }
    }

    // --- startup ---

    private void start() {
        desk.type( "person" ).icon( "user.png" ).creatable().define();
        desk.type( "group" ).icon( "group.png" ).container().accepts( "person" ).creatable().define();
        desk.type( "product" ).icon( "subprogram.png" ).creatable().define();
        desk.type( "order" ).icon( "group.png" ).container().accepts( "product" ).creatable().define();

        Node users = create( "group", "users", DesktopApi.DESKTOP, null, null );
        Node petri = create( "person", "Petri", DesktopApi.DESKTOP, null, null );
        create( "person", "Matt", users.id, null, null );
        create( "order", "Order 1", DesktopApi.DESKTOP, null, null );
        create( "product", "Coffee", DesktopApi.DESKTOP, null, null ).props.put( "Price", "4.50" );
        create( "product", "Tea", DesktopApi.DESKTOP, null, null ).props.put( "Price", "3.20" );
        petri.props.put( "Email", "petri@example.com" );
        refreshAll();

        desk.onOpen( this::openDetails );
        desk.onDrop( this::handleDrop );
        desk.onDeleteRequest( this::handleDelete );
        desk.onCreateRequest( r -> {
            Node n = create( r.type(), r.name(), r.parentId(), r.x(), r.y() );
            refreshStatus( n.parent );
        } );
    }

    // --- data model ---

    /** Creates the object both in memory and in the host. */
    private Node create(String type, String name, String parent, Integer x, Integer y) {
        Node n = new Node( "n" + counter++, type, name, parent );
        n.x = x;
        n.y = y;
        switch (type) {
            case "person" -> { n.props.put( "Email", "" ); n.props.put( "Role", "" ); }
            case "product" -> { n.props.put( "Price", "0" ); n.props.put( "Quantity", "1" ); }
            default -> { }
        }
        nodes.put( n.id, n );
        desk.add( n.id, parent, type, name, x, y );
        return n;
    }

    private boolean isContainer(Node n) { return n.type.equals( "group" ) || n.type.equals( "order" ); }

    private boolean accepts(String targetId, Node item) {
        if (targetId.equals( DesktopApi.DESKTOP )) return true;
        Node target = nodes.get( targetId );
        if (target == null) return false;
        return switch (target.type) {
            case "group" -> item.type.equals( "person" );
            case "order" -> item.type.equals( "product" );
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

    /** The container's status line: the group's member count or the order's summary (price times quantity). */
    private void refreshStatus(String id) {
        Node n = nodes.get( id );
        if (n == null || !isContainer( n )) return;
        List<Node> kids = childrenOf( id );
        if (n.type.equals( "group" )) {
            desk.status( id, "Members: " + kids.size() );
            return;
        }
        BigDecimal total = BigDecimal.ZERO;
        BigDecimal qtySum = BigDecimal.ZERO;
        int incomplete = 0;
        for (Node k : kids) {
            BigDecimal price = Numbers.parse( k.props.get( "Price" ) );
            String qtyText = k.props.getOrDefault( "Quantity", "" );
            BigDecimal qty = qtyText.isBlank() ? BigDecimal.ONE : Numbers.parse( qtyText );   // an empty quantity = 1
            if (price == null || qty == null) { incomplete++; continue; }
            qtySum = qtySum.add( qty );
            total = total.add( price.multiply( qty ) );
        }
        String text = "Products: " + Numbers.formatNumber( qtySum ) + "   Total: " + Numbers.formatMoney( total ) + " €";
        if (incomplete > 0) text += " (" + incomplete + " rows lack a price or a quantity)";
        desk.status( id, text );
    }

    // --- dropping ---

    private void handleDrop(DesktopApi.Drop drop) {
        Node item = nodes.get( drop.itemId() );
        if (item == null || !accepts( drop.targetId(), item )) {   // the module checks the rules itself too
            drop.reject();
            return;
        }
        boolean changesContainer = !drop.targetId().equals( item.parent ) || drop.copy();
        Node target = nodes.get( drop.targetId() );
        if (changesContainer && target != null && target.type.equals( "order" )) {
            askQuantity( drop, item, target );
        } else if (changesContainer && target != null && target.type.equals( "group" )) {
            askRole( drop, item, target );
        } else {
            apply( drop, item );
        }
    }

    // When dropping on an order the quantity is asked (a positive number); cancelling cancels the drop
    private void askQuantity(DesktopApi.Drop drop, Node item, Node order) {
        String initial = item.props.getOrDefault( "Quantity", "1" );
        host.prompt( "Quantity", "How many \"" + item.name + "\" are added to the order \"" + order.name + "\"?", initial, answer -> {
            if (answer == null) { drop.reject(); return; }
            BigDecimal qty = Numbers.parse( answer );
            if (qty == null || qty.signum() <= 0) {
                askQuantity( drop, item, order );   // invalid: asked again
                return;
            }
            apply( drop, item, "Quantity", answer.trim() );
        } );
    }

    // When dropping on a group the role is asked (may stay empty)
    private void askRole(DesktopApi.Drop drop, Node item, Node group) {
        host.prompt( "Role", "What is the role of \"" + item.name + "\" in the group \"" + group.name + "\"?", item.props.getOrDefault( "Role", "" ), answer -> {
            if (answer == null) { drop.reject(); return; }
            apply( drop, item, "Role", answer.trim() );
        } );
    }

    private void apply(DesktopApi.Drop drop, Node item) { apply( drop, item, null, null ); }

    // A move or a copy (Ctrl); the state changes are sent before the drop_result answer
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

    // A deep copy: the container's contents are copied too (SPEC.md 2.3)
    private Node copyTree(Node src, String parent, Integer x, Integer y) {
        Node copy = create( src.type, src.name, parent, x, y );
        copy.props.clear();
        copy.props.putAll( src.props );
        for (Node k : new ArrayList<>( childrenOf( src.id ) )) copyTree( k, copy.id, k.x, k.y );
        refreshStatus( copy.id );
        return copy;
    }

    // --- deletion and details ---

    private void handleDelete(String id) {
        Node n = nodes.get( id );
        if (n == null) return;
        host.messageBox( "Delete", "Delete \"" + n.name + "\"?", "question", List.of( "yes", "no" ), button -> {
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

    // A non-container's double click: the field form as a host window
    private void openDetails(String id) {
        Node n = nodes.get( id );
        if (n == null) return;
        HostWindow w = host.window( "details-" + id, n.name + " (" + n.type + ")" ).size( 380, 260 );
        for (Map.Entry<String, String> e : n.props.entrySet()) {
            w.add( Ui.label( e.getKey() + ":" ) );
            w.add( Ui.textInput( e.getKey() ).text( e.getValue() ) );
        }
        w.add( Ui.spacer() );
        w.add( Ui.button( "save", "Save" ) );
        w.onClick( "save", e -> {
            for (String key : n.props.keySet()) n.props.put( key, e.text( key ) );
            refreshStatus( n.parent );
            w.close();
        } );
        w.show();
    }
}
