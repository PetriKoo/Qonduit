package qonduit.client;

import java.util.ArrayList;
import java.util.List;
import qonduit.client.HostWm.Area;
import qonduit.client.HostWm.Rect;

/**
 * Valmiita ikkunoiden asetteluja: laskevat jokaiselle ikkunalle suorakulmion (kehys mukaan lukien) työpöytäalueella.
 * Käytä {@link HostWm#placeOuter}illa.
 *
 * @author petri
 */
public final class WmLayouts {

    private WmLayouts() { }

    /** Ruudukko: sarakkeita ceil(sqrt(n)), rivit jakautuvat tasan; viimeisen rivin ikkunat levenevät täyttämään rivin. */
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

    /** Pääikkuna vasemmalla ({@code ratio} leveydestä, esim. 0.6) ja loput pinossa oikealla. Yksi ikkuna täyttää alueen. */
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
