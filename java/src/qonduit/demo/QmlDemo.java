package qonduit.demo;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * QML-komponentti isännän ikkunassa: ulkoasu ja animaatiot ovat QML:ää, logiikka Javaa. Moduuli antaa QML:lle tietoa
 * ({@code host.data}) ja saa tapahtumat ({@code host.send}). Napsauta ikkunaa kasvattaaksesi laskuria.
 * Suorita isännän ollessa käynnissä: {@code java -cp dist/PKDesktop.jar qonduit.demo.QmlDemo}
 *
 * @author petri
 */
public class QmlDemo {

    static final String QML = """
            import QtQuick
            import QtQuick.Controls

            Rectangle {
                id: root
                property int count: host.data.count
                color: "#1f2937"

                MouseArea { anchors.fill: parent; onClicked: host.send("lisaa") }

                Column {
                    anchors.centerIn: parent
                    spacing: 14
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: host.data.otsikko
                        color: "#9ca3af"
                        font.pixelSize: 16
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: root.count
                        color: "white"
                        font.pixelSize: 64
                        Behavior on scale { NumberAnimation { duration: 120 } }
                        onTextChanged: { scale = 1.25; scale = 1.0 }
                    }
                    Button {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Nollaa"
                        onClicked: host.send("nollaa", { syy: "käyttäjä" })
                    }
                }
            }
            """;

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "QmlDemo" )) {
            AtomicInteger count = new AtomicInteger();
            HostWindow w = host.window( "main", "QML-esimerkki" ).size( 360, 300 )
                    .add( Ui.qml( "ui", QML ).data( Map.of( "count", 0, "otsikko", "Napsautuksia" ) ) );
            w.onQmlEvent( "ui", (name, value) -> {
                switch (name) {
                    case "lisaa" -> w.setQmlData( "ui", "count", count.incrementAndGet() );
                    case "nollaa" -> {
                        count.set( 0 );
                        w.setQmlData( "ui", Map.of( "count", 0, "otsikko", "Nollattu (" + ((Map<?, ?>) value).get( "syy" ) + ")" ) );
                    }
                    default -> { }
                }
            } );
            w.onQmlError( "ui", msg -> System.err.println( "QML-virhe: " + msg ) );
            w.onClose( host::stop );
            w.show();
            host.run();
        }
    }
}
