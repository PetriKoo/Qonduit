package qonduit.demo;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicInteger;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * The smallest possible module: an ordinary window with a text and a button. Pressing the button updates the text.
 * Run while the host is running: {@code java -cp java/dist/qonduit.jar qonduit.demo.HelloWorld}
 *
 * @author petri
 */
public class HelloWorld {

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "HelloWorld" )) {    // 1. connect to the host
            AtomicInteger clicks = new AtomicInteger();

            HostWindow window = host.window( "main", "Hello world" )    // 2. describe the window: title, size, contents
                    .size( 320, 160 )
                    .add( Ui.label( "greeting", "Hello world!" ) )
                    .add( Ui.button( "hello", "Press me" ) );

            window.onClick( "hello", e ->                               // 3. react to the user
                    window.setText( "greeting", "Pressed " + clicks.incrementAndGet() + " times" ) );
            window.onClose( host::stop );                               // closing the window ends the module

            window.show();                                              // 4. show the window
            host.run();                                                 // 5. handle events until the connection ends
        }
    }
}
