package qonduit.client;

import java.util.ArrayList;
import java.util.List;
import qonduit.client.HostWm.Area;
import qonduit.client.HostWm.Rect;

/**
 * Ready-made window layouts: they compute a rectangle (frame included) in the desktop area for every window.
 * Use them with {@link HostWm#placeOuter}.
 *
 * @author petri
 */
public final class WmLayouts {

    private WmLayouts() { }

    /** Grid: ceil(sqrt(n)) columns, the rows share the height evenly; the windows of the last row widen to fill the row. */
    public static List<Rect> grid(int n, Area area) {
        List<Rect> out = new ArrayList<>();
        if (n <= 0) return out;
        int cols = (int) Math.ceil( Math.sqrt( n ) );
        int rows = (int) Math.ceil( n / (double) cols );
        int ch = area.height() / rows;
        for (int i = 0; i < n; i++) {
            int row = i / cols;
            int inRow = row == rows - 1 ? n - row * cols : cols;
            int cw = area.width() / inRow;
            out.add( new Rect( area.x() + (i % cols) * cw, area.y() + row * ch, cw, ch ) );
        }
        return out;
    }

    /** The master window on the left ({@code ratio} of the width, e.g. 0.6) and the rest stacked on the right. One window fills the area. */
    public static List<Rect> mainStack(int n, Area area, double ratio) {
        List<Rect> out = new ArrayList<>();
        if (n <= 0) return out;
        if (n == 1) {
            out.add( new Rect( area.x(), area.y(), area.width(), area.height() ) );
            return out;
        }
        int mw = (int) (area.width() * ratio);
        out.add( new Rect( area.x(), area.y(), mw, area.height() ) );
        int sh = area.height() / (n - 1);
        for (int i = 1; i < n; i++) out.add( new Rect( area.x() + mw, area.y() + (i - 1) * sh, area.width() - mw, sh ) );
        return out;
    }
}
