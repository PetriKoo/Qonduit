package qonduit.client;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * A window rule ({@link HostWm#setRules}): conditions ({@code match}) and what is done to a matching window. Every
 * property is decided by the first matching rule that sets it; a rule without conditions matches all windows.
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

    /** Starts a rule; conditions are added with {@link #windowClass}, {@link #titleContains} and {@link #windowType}. */
    public static WmRule match() { return new WmRule(); }

    /** The program's WM_CLASS (class or instance, case-insensitive). */
    public WmRule windowClass(String cls) { match.put( "class", cls ); return this; }

    /** The title contains the text (case-insensitive). */
    public WmRule titleContains(String text) { match.put( "title_contains", text ); return this; }

    /** {@code normal} or {@code dialog} (the program's own "transient" window). */
    public WmRule windowType(String type) { match.put( "type", type ); return this; }

    /** {@code cascade} (default), {@code center}, {@code client}, {@code top_left}, {@code top_right}, {@code bottom_left}, {@code bottom_right}. */
    public WmRule place(String place) { rule.put( "place", place ); return this; }

    /** A fixed position (the client area's top left corner in the desktop area). */
    public WmRule at(int x, int y) { rule.put( "x", x ); rule.put( "y", y ); return this; }

    /** A fixed size (client area, at least 50×50). */
    public WmRule size(int width, int height) { rule.put( "width", width ); rule.put( "height", height ); return this; }

    /** {@code normal}, {@code maximized}, {@code minimized} or {@code fullscreen} (fills the desktop area without a frame). */
    public WmRule state(String state) { rule.put( "state", state ); return this; }

    public WmRule decorated(boolean decorated) { rule.put( "decorated", decorated ); return this; }

    /** False: no button in the taskbar. */
    public WmRule taskbar(boolean taskbar) { rule.put( "taskbar", taskbar ); return this; }

    /** The workspace the window opens on (from 0; -1 = all). */
    public WmRule workspace(int workspace) { rule.put( "workspace", workspace ); return this; }

    public Map<String, Object> toMap() {
        Map<String, Object> m = new LinkedHashMap<>();
        if (!match.isEmpty()) m.put( "match", new LinkedHashMap<>( match ) );
        m.putAll( rule );
        return m;
    }
}
