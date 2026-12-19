package pkdesktop.app;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.function.Supplier;
import qonduit.client.HostClient;

/**
 * The extra parts of the panel: quick-launch buttons, a battery indicator and a volume indicator.
 * <ul>
 *   <li>Java reads the facts (installed programs, /sys, wpctl) and pushes them to the taskbar QML as data ({@code host.data}).</li>
 *   <li>The QML draws them and reports clicks back as {@code shell_qml_event}s ({@code launch}, {@code volume}).</li>
 * </ul>
 * The host knows nothing about batteries or volume: it only carries the data in one direction and the clicks in the other.
 */
final class PanelWidgets {

    private final HostClient host;
    private final Map<String, String> env;
    private final ShellSettings settings;
    private final Supplier<List<AppEntries.Entry>> installed;
    private final ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor( r -> {
        Thread t = new Thread( r, "panel-widgets" );
        t.setDaemon( true );
        return t;
    } );

    PanelWidgets(HostClient host, Map<String, String> env, ShellSettings settings, Supplier<List<AppEntries.Entry>> installed) {
        this.host = host;
        this.env = env;
        this.settings = settings;
        this.installed = installed;
    }

    void start() {
        host.ui().onShellQmlEvent( this::onEvent );
        timer.scheduleWithFixedDelay( this::pushLaunchers, 1, 30, TimeUnit.SECONDS );   // the installed-program list changes when programs are installed
        timer.scheduleWithFixedDelay( this::pushStatus, 0, 3, TimeUnit.SECONDS );
    }

    void stop() { timer.shutdownNow(); }

    // --- data to the QML ---

    /** The programs listed in setting {@code panel.launchers} (comma-separated .desktop ids, e.g. "firefox,xterm"). */
    private void pushLaunchers() {
        String wanted = settings.get( "panel.launchers" );
        List<Map<String, Object>> list = new ArrayList<>();
        if (wanted != null) {
            for (String id : wanted.split( "\\s*,\\s*" )) {
                for (AppEntries.Entry e : installed.get()) {
                    if (!e.id().equals( id ) && !e.id().equals( id + ".desktop" )) continue;
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put( "id", e.id() );
                    m.put( "name", e.name() );
                    String icon = IconData.dataUrl( e.icon(), env );
                    m.put( "icon", icon == null ? "" : icon );
                    list.add( m );
                    break;
                }
            }
        }
        host.ui().setShellQml( "taskbar", null, Map.of( "launchers", list ) );
    }

    private void pushStatus() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "battery", battery() );
        data.put( "volume", volume() );
        host.ui().setShellQml( "taskbar", null, data );
    }

    /** First battery under /sys/class/power_supply. */
    private static Map<String, Object> battery() {
        Path root = Path.of( "/sys/class/power_supply" );
        try (var dirs = Files.list( root )) {
            for (Path d : (Iterable<Path>) dirs.sorted()::iterator) {
                if (!"Battery".equals( read( d.resolve( "type" ) ) )) continue;
                String cap = read( d.resolve( "capacity" ) );
                if (cap == null) continue;
                String status = read( d.resolve( "status" ) );
                return Map.of( "present", true, "percent", Integer.parseInt( cap ), "charging", "Charging".equals( status ) || "Full".equals( status ) );
            }
        } catch (IOException | NumberFormatException ex) {
            // no battery information: a desktop computer
        }
        return Map.of( "present", false );
    }

    /** Output volume from WirePlumber (wpctl) or, failing that, PulseAudio (pactl). */
    private static Map<String, Object> volume() {
        if (AppEntries.executableExists( "wpctl" )) {
            String out = capture( List.of( "wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@" ) );   // "Volume: 0.45" or "Volume: 0.45 [MUTED]"
            if (out != null && out.startsWith( "Volume:" )) {
                try {
                    int percent = (int) Math.round( Double.parseDouble( out.substring( 7 ).trim().split( "\\s+" )[0] ) * 100 );
                    return Map.of( "available", true, "percent", percent, "muted", out.contains( "[MUTED]" ) );
                } catch (NumberFormatException ex) {
                    // fall through to pactl
                }
            }
        }
        if (AppEntries.executableExists( "pactl" )) {
            String vol = capture( List.of( "pactl", "get-sink-volume", "@DEFAULT_SINK@" ) );   // "Volume: front-left: 29491 /  45% / -20.00 dB, ..."
            String mute = capture( List.of( "pactl", "get-sink-mute", "@DEFAULT_SINK@" ) );   // "Mute: no"
            if (vol != null) {
                var m = java.util.regex.Pattern.compile( "(\\d+)%" ).matcher( vol );
                if (m.find()) return Map.of( "available", true, "percent", Integer.parseInt( m.group( 1 ) ), "muted", mute != null && mute.contains( "yes" ) );
            }
        }
        return Map.of( "available", false );
    }

    // --- clicks from the QML ---

    @SuppressWarnings("unchecked")
    private void onEvent(String name, Object value) {
        Map<String, Object> v = value instanceof Map ? (Map<String, Object>) value : Map.of();
        switch (name) {
            case "launch" -> {
                for (AppEntries.Entry e : installed.get()) {
                    if (e.id().equals( String.valueOf( v.get( "id" ) ) )) {
                        String err = AppEntries.launch( e, List.of(), SessionModule.launchEnv( env ) );
                        if (err != null) System.err.println( "Launch failed (" + e.name() + "): " + err );
                    }
                }
            }
            case "volume" -> {
                String action = switch (String.valueOf( v.get( "action" ) )) {
                    case "up" -> "volume-up";
                    case "down" -> "volume-down";
                    default -> "volume-mute";
                };
                SessionTools.perform( action, env );
                timer.execute( this::pushStatus );     // show the new value at once instead of after the next poll
            }
            default -> { }
        }
    }

    // --- helpers ---

    private static String read(Path file) {
        try {
            return Files.readString( file ).trim();
        } catch (IOException ex) {
            return null;
        }
    }

    private static String capture(List<String> cmd) {
        try {
            Process p = new ProcessBuilder( cmd ).redirectErrorStream( true ).start();
            String out = new String( p.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8 ).trim();
            if (!p.waitFor( 2, TimeUnit.SECONDS )) p.destroyForcibly();
            return out;
        } catch (IOException | InterruptedException ex) {
            return null;
        }
    }
}
