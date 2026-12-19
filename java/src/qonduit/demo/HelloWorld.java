package qonduit.demo;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicInteger;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * Pienin mahdollinen moduuli: tavallinen ikkuna, jossa on teksti ja painike. Painikkeen painallus päivittää tekstin.
 * Suorita isännän ollessa käynnissä: {@code java -cp dist/PKDesktop.jar qonduit.demo.HelloWorld}
 *
 * @author petri
 */
public class HelloWorld {

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "HelloWorld" )) {    // 1. yhdistä isäntään
            AtomicInteger clicks = new AtomicInteger();

            HostWindow window = host.window( "main", "Hei maailma" )    // 2. kuvaa ikkuna: otsikko, koko, sisältö
                    .size( 320, 160 )
                    .add( Ui.label( "greeting", "Hei maailma!" ) )
                    .add( Ui.button( "hello", "Paina minua" ) );

            window.onClick( "hello", e ->                               // 3. reagoi käyttäjään
                    window.setText( "greeting", "Painettu " + clicks.incrementAndGet() + " kertaa" ) );
            window.onClose( host::stop );                               // ikkunan sulkeminen päättää moduulin

            window.show();                                              // 4. näytä ikkuna
            host.run();                                                 // 5. käsittele tapahtumat, kunnes yhteys päättyy
        }
    }
}
