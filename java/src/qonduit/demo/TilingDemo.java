package qonduit.demo;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import qonduit.client.HostClient;
import qonduit.client.HostWm;
import qonduit.client.WmLayouts;
import qonduit.client.WmRule;

/**
 * Window management in Java: a tiling policy that places other programs' windows in a grid. The module follows the windows
 * ({@link HostWm#onWindowAdded}) and puts each one in a grid cell ({@link HostWm#moveResize}); the host handles frames,
 * focus and painting. Windows open in the right place at once, because the rules ({@link HostWm#setRules}) give them an
 * initial size of the desktop area.
 *
 * <p>Run while the host is running: {@code java -cp java/dist/qonduit.jar qonduit.demo.TilingDemo}
 *
 * @author petri
 */
public class TilingDemo {

    private final HostWm wm;
    private final List<Long> order = new ArrayList<>();   // the tiled windows in order of arrival

    TilingDemo(HostWm wm) {
        this.wm = wm;
    }

    void start() {
        wm.setRules( List.of( WmRule.match().windowType( "dialog" ).place( "center" ).toMap() ) );   // dialogs are not tiled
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

    /** Divides the desktop area into a grid ({@link WmLayouts#grid}); the frames' size is taken into account ({@link HostWm#placeOuter}). */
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
