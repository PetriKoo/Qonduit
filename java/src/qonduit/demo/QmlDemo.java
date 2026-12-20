package qonduit.demo;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * A QML component in a host window: the look and animations are QML, the logic Java. The module gives the QML data
 * ({@code host.data}) and gets events ({@code host.send}). Click the window to increase the counter.
 * Run while the host is running: {@code java -cp java/dist/qonduit.jar qonduit.demo.QmlDemo}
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

                MouseArea { anchors.fill: parent; onClicked: host.send("add") }

                Column {
                    anchors.centerIn: parent
                    spacing: 14
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: host.data.caption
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
                        text: "Reset"
                        onClicked: host.send("reset", { reason: "user" })
                    }
                }
            }
            """;

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "QmlDemo" )) {
            AtomicInteger count = new AtomicInteger();
            HostWindow w = host.window( "main", "QML example" ).size( 360, 300 )
                    .add( Ui.qml( "ui", QML ).data( Map.of( "count", 0, "caption", "Clicks" ) ) );
            w.onQmlEvent( "ui", (name, value) -> {
                switch (name) {
                    case "add" -> w.setQmlData( "ui", "count", count.incrementAndGet() );
                    case "reset" -> {
                        count.set( 0 );
                        w.setQmlData( "ui", Map.of( "count", 0, "caption", "Reset (" + ((Map<?, ?>) value).get( "reason" ) + ")" ) );
                    }
                    default -> { }
                }
            } );
            w.onQmlError( "ui", msg -> System.err.println( "QML error: " + msg ) );
            w.onClose( host::stop );
            w.show();
            host.run();
        }
    }
}
