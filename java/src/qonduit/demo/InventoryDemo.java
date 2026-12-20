package qonduit.demo;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * Example module "Inventory": a product search into a table. Run while the host is running:
 * {@code java -cp java/dist/qonduit.jar qonduit.demo.InventoryDemo}
 *
 * @author petri
 */
public class InventoryDemo {

    private static final List<String> COLUMNS = List.of( "Code", "Name", "Stock", "Price" );

    // Example data; in a real module this would come from a database
    private static final List<List<String>> PRODUCTS = new ArrayList<>();

    static {
        String[] names = { "Screwdriver", "Hammer", "Pliers", "Saw", "Screw 4x40", "Nail 75mm", "Drill", "Tape measure", "Spirit level", "Sandpaper" };
        for (int i = 0; i < 200; i++) {
            String name = names[i % names.length] + " " + ( 1 + i / names.length );
            PRODUCTS.add( List.of( String.format( "100%03d", i ), name, String.valueOf( ( i * 7 ) % 60 ), String.format( "%.2f", 1.5 + ( i % 40 ) * 2.35 ) ) );
        }
    }

    static List<List<String>> search(String query) {
        String q = query.trim().toLowerCase( Locale.ROOT );
        List<List<String>> result = new ArrayList<>();
        for (List<String> p : PRODUCTS) {
            if (q.isEmpty() || p.get( 0 ).contains( q ) || p.get( 1 ).toLowerCase( Locale.ROOT ).contains( q )) result.add( p );
        }
        return result;
    }

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "Inventory" )) {
            HostWindow main = host.window( "main", "Inventory – product search" ).size( 720, 480 )
                    .add( Ui.label( "Enter a product code or name:" ) )
                    .add( Ui.hbox(
                            Ui.textInput( "query" ).placeholder( "E.g. screw or 100234" ).stretch( 1 ),
                            Ui.button( "search", "Search products" ).isDefault( true ) ) )
                    .add( Ui.checkbox( "instock", "Only products in stock" ) )
                    .add( Ui.table( "results" ).stretch( 1 ).inline( COLUMNS, search( "" ) ) )
                    .add( Ui.label( "status", PRODUCTS.size() + " products" ) );

            main.onClick( "search", e -> runSearch( main, e.text( "query" ), e.bool( "instock" ) ) );
            main.onSubmit( "query", e -> runSearch( main, e.text( "query" ), e.bool( "instock" ) ) );
            main.onToggle( "instock", e -> runSearch( main, e.text( "query" ), e.bool( "instock" ) ) );

            // A double click opens the product's details in a window of their own
            main.onRowActivated( "results", e -> {
                String code = e.row().get( "Code" );
                HostWindow detail = host.window( "detail-" + code, e.row().get( "Name" ) ).size( 360, 220 )
                        .add( Ui.group( "Product " + code,
                                Ui.label( "Name: " + e.row().get( "Name" ) ),
                                Ui.label( "In stock: " + e.row().get( "Stock" ) + " pcs" ),
                                Ui.label( "Price: " + e.row().get( "Price" ) + " €" ) ) )
                        .add( Ui.spacer() )
                        .add( Ui.button( "close", "Close" ) );
                detail.onClick( "close", ev -> detail.close() );
                detail.show();
            } );

            main.onClose( host::stop );   // closing the main window ends the module
            main.show();
            host.run();
        }
    }

    private static void runSearch(HostWindow w, String query, boolean inStockOnly) {
        List<List<String>> rows = new ArrayList<>();
        for (List<String> r : search( query )) {
            if (!inStockOnly || Integer.parseInt( r.get( 2 ) ) > 0) rows.add( r );
        }
        w.setTable( "results", COLUMNS, rows );
        w.setText( "status", rows.size() + " products" );
    }
}
