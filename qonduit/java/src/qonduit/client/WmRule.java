package qonduit.client;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Ikkunasääntö ({@link HostWm#setRules}): ehdot ({@code match}) ja mitä osuvalle ikkunalle tehdään. Jokaisen
 * ominaisuuden määrää ensimmäinen sitä asettava osuva sääntö; ehdoton sääntö osuu kaikkiin ikkunoihin.
 *
 * <pre>{@code
 * WmRule.match().windowClass("xterm").place("center").size(800, 500).toMap()
 * }</pre>
 *
 * @author petri
 */
public final class WmRule {

    private final Map<String, Object> match = new LinkedHashMap<>();
    private final Map<String, Object> rule = new LinkedHashMap<>();

    private WmRule() { }

    /** Alkaa säännön; ehdot lisätään metodeilla {@link #windowClass}, {@link #titleContains} ja {@link #windowType}. */
    public static WmRule match() { return new WmRule(); }

    /** Ohjelman WM_CLASS (luokka tai instanssi, kirjainkoolla ei väliä). */
    public WmRule windowClass(String cls) { match.put( "class", cls ); return this; }

    /** Otsikko sisältää tekstin (kirjainkoolla ei väliä). */
    public WmRule titleContains(String text) { match.put( "title_contains", text ); return this; }

    /** {@code normal} tai {@code dialog} (ohjelman oma "transient"-ikkuna). */
    public WmRule windowType(String type) { match.put( "type", type ); return this; }

    /** {@code cascade} (oletus), {@code center}, {@code client}, {@code top_left}, {@code top_right}, {@code bottom_left}, {@code bottom_right}. */
    public WmRule place(String place) { rule.put( "place", place ); return this; }

    /** Kiinteä paikka (asiakasalueen vasen yläkulma työpöytäalueella). */
    public WmRule at(int x, int y) { rule.put( "x", x ); rule.put( "y", y ); return this; }

    /** Kiinteä koko (asiakasalue, vähintään 50×50). */
    public WmRule size(int width, int height) { rule.put( "width", width ); rule.put( "height", height ); return this; }

    /** {@code normal}, {@code maximized}, {@code minimized} tai {@code fullscreen} (täyttää työpöytäalueen ilman kehystä). */
    public WmRule state(String state) { rule.put( "state", state ); return this; }

    public WmRule decorated(boolean decorated) { rule.put( "decorated", decorated ); return this; }

    /** Epätosi: ei painiketta tehtäväpalkissa. */
    public WmRule taskbar(boolean taskbar) { rule.put( "taskbar", taskbar ); return this; }

    /** Työtila, johon ikkuna avautuu (0 alkaen; -1 = kaikki). */
    public WmRule workspace(int workspace) { rule.put( "workspace", workspace ); return this; }

    public Map<String, Object> toMap() {
        Map<String, Object> m = new LinkedHashMap<>();
        if (!match.isEmpty()) m.put( "match", new LinkedHashMap<>( match ) );
        m.putAll( rule );
        return m;
    }
}
