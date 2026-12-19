package qonduit.demo;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import qonduit.client.HostClient;
import qonduit.client.HostWm;
import qonduit.client.WmLayouts;
import qonduit.client.WmRule;

/**
 * Ikkunanhallinta Javalla: ruudukkoon asettava ("tiling") sääntö muiden ohjelmien ikkunoille. Moduuli seuraa ikkunoita
 * ({@link HostWm#onWindowAdded}) ja asettaa jokaisen ruudukon soluun ({@link HostWm#moveResize}); isäntä hoitaa kehykset,
 * kohdistuksen ja piirron. Ikkunat avautuvat jo oikeassa paikassa, koska säännöt ({@link HostWm#setRules}) antavat niille
 * työpöytäalueen kokoisen aloituskoon.
 *
 * <p>Suorita isännän ollessa käynnissä: {@code java -cp dist/PKDesktop.jar qonduit.demo.TilingDemo}
 *
 * @author petri
 */
public class TilingDemo {

    private final HostWm wm;
    private final List<Long> order = new ArrayList<>();   // tiilitettävät ikkunat saapumisjärjestyksessä

    TilingDemo(HostWm wm) {
        this.wm = wm;
    }

    void start() {
        wm.setRules( List.of( WmRule.match().windowType( "dialog" ).place( "center" ).toMap() ) );   // valintaikkunat eivät tiility
        wm.onWindowAdded( w -> {
            if (w.type().equals( "normal" ) && !order.contains( w.xid() )) order.add( w.xid() );
            arrange();
        } );
        wm.onWindowRemoved( xid -> {
            order.remove( xid );
            arrange();
        } );
        wm.onAreaChanged( a -> arrange() );
        wm.subscribe();
    }

    /** Jakaa työpöytäalueen ruudukkoon ({@link WmLayouts#grid}); kehysten koko huomioidaan ({@link HostWm#placeOuter}). */
    private void arrange() {
        HostWm.Area area = wm.area();
        if (order.isEmpty() || area.width() == 0) return;
        List<HostWm.Rect> cells = WmLayouts.grid( order.size(), area );
        for (int i = 0; i < order.size(); i++) {
            HostWm.Window w = wm.window( order.get( i ) );
            if (w != null) wm.placeOuter( w, cells.get( i ) );
        }
    }

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "TilingDemo" )) {
            new TilingDemo( host.wm() ).start();
            host.run();
        }
    }
}
