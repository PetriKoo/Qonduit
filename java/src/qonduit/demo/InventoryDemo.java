package qonduit.demo;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * Esimerkkimoduuli "Varasto": tuotehaku taulukkoon. Suorita isännän ollessa käynnissä:
 * {@code java -cp dist/PKDesktop.jar qonduit.demo.InventoryDemo}
 *
 * @author petri
 */
public class InventoryDemo {

    private static final List<String> COLUMNS = List.of( "Koodi", "Nimi", "Varasto", "Hinta" );

    // Esimerkkidataa; oikeassa moduulissa tämä tulisi tietokannasta
    private static final List<List<String>> PRODUCTS = new ArrayList<>();

    static {
        String[] names = { "Ruuvimeisseli", "Vasara", "Pihdit", "Saha", "Ruuvi 4x40", "Naula 75mm", "Porakone", "Mittanauha", "Vesivaaka", "Hiomapaperi" };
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
        try (HostClient host = HostClient.connect( "Varasto" )) {
            HostWindow main = host.window( "main", "Varasto – tuotehaku" ).size( 720, 480 )
                    .add( Ui.label( "Syötä tuotekoodi tai nimi:" ) )
                    .add( Ui.hbox(
                            Ui.textInput( "query" ).placeholder( "Esim. ruuvi tai 100234" ).stretch( 1 ),
                            Ui.button( "search", "Hae tuotteet" ).isDefault( true ) ) )
                    .add( Ui.checkbox( "instock", "Vain varastossa olevat" ) )
                    .add( Ui.table( "results" ).stretch( 1 ).inline( COLUMNS, search( "" ) ) )
                    .add( Ui.label( "status", PRODUCTS.size() + " tuotetta" ) );

            main.onClick( "search", e -> runSearch( main, e.text( "query" ), e.bool( "instock" ) ) );
            main.onSubmit( "query", e -> runSearch( main, e.text( "query" ), e.bool( "instock" ) ) );
            main.onToggle( "instock", e -> runSearch( main, e.text( "query" ), e.bool( "instock" ) ) );

            // Kaksoisklikkaus avaa tuotteen tiedot omaan ikkunaansa
            main.onRowActivated( "results", e -> {
                String code = e.row().get( "Koodi" );
                HostWindow detail = host.window( "detail-" + code, e.row().get( "Nimi" ) ).size( 360, 220 )
                        .add( Ui.group( "Tuote " + code,
                                Ui.label( "Nimi: " + e.row().get( "Nimi" ) ),
                                Ui.label( "Varastosaldo: " + e.row().get( "Varasto" ) + " kpl" ),
                                Ui.label( "Hinta: " + e.row().get( "Hinta" ) + " €" ) ) )
                        .add( Ui.spacer() )
                        .add( Ui.button( "close", "Sulje" ) );
                detail.onClick( "close", ev -> detail.close() );
                detail.show();
            } );

            main.onClose( host::stop );   // pääikkunan sulkeminen päättää moduulin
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
        w.setText( "status", rows.size() + " tuotetta" );
    }
}
