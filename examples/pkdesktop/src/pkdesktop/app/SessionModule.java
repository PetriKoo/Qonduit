package pkdesktop.app;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import pkdesktop.TypeLoader;
import qonduit.client.DesktopApi;
import qonduit.client.HostClient;
import qonduit.client.Menu;

/**
 * PKDesktop as an ordinary desktop environment: no login and no object model, but the user's real home folder.
 * <ul>
 *   <li>the Start menu comes from the installed programs ({@code .desktop} files, freedesktop.org), by category ({@link AppEntries});
 *       the menu is updated when programs are installed or removed</li>
 *   <li>the desktop has the contents of the desktop folder ({@code XDG_DESKTOP_DIR}, e.g. ~/Työpöytä), and they work ({@link FolderDesktop})</li>
 *   <li>the programs of {@code ~/.config/autostart} are started at the beginning of the session</li>
 * </ul>
 * Starting: {@code java -jar dist/PKDesktop.jar --session} (the option {@code --no-autostart} skips the autostart).
 * Folders: the environment variables {@code HOME}, {@code XDG_CONFIG_HOME}, {@code XDG_DATA_HOME}, {@code XDG_DATA_DIRS}, {@code XDG_CONFIG_DIRS}.
 *
 * @author petri
 */
public final class SessionModule {

    static final String DESKTOP_NAME = "PKDesktop";

    private static final Map<String, String> CATEGORY_ICONS = Map.ofEntries(
            Map.entry( "AudioVideo", "applications-multimedia" ), Map.entry( "Development", "applications-development" ),
            Map.entry( "Education", "applications-education" ), Map.entry( "Game", "applications-games" ),
            Map.entry( "Graphics", "applications-graphics" ), Map.entry( "Network", "applications-internet" ),
            Map.entry( "Office", "applications-office" ), Map.entry( "Science", "applications-science" ),
            Map.entry( "Settings", "preferences-system" ), Map.entry( "System", "applications-system" ),
            Map.entry( "Utility", "applications-utilities" ), Map.entry( "Other", "applications-other" ) );

    private static final Pattern ICON_NAME = Pattern.compile( "[A-Za-z0-9._+-]{1,128}" );

    private final HostClient host;
    private final Map<String, String> env;
    private final Path home;
    private final Locale locale;
    private final ScreenSettings texts;
    private final ShellSettings settings;
    private final IconZoom zoom;
    private final Map<String, AppEntries.Entry> apps = new HashMap<>();   // menu entry identifier -> program
    private FolderDesktop folders;
    private DirWatcher appWatcher;
    private Dialogs dialogs;
    private List<AppEntries.Entry> installed = List.of();

    private SessionModule(HostClient host, Map<String, String> env, Path home, Path configDir) {
        this.host = host;
        this.env = env;
        this.home = home;
        this.locale = AppEntries.localeFromEnv( env );
        this.texts = ScreenSettings.load();
        this.settings = new ShellSettings( configDir.resolve( "settings.properties" ) );
        this.zoom = new IconZoom( host, settings );
    }

    public static void main(String[] args) throws Exception {
        run( args );
    }

    /** Runs the session until the host closes. */
    public static void run(String[] args) throws Exception {
        boolean autostart = true;
        for (String a : args) if (a.equals( "--no-autostart" )) autostart = false;
        Map<String, String> env = System.getenv();
        Path home = Path.of( env.getOrDefault( "HOME", System.getProperty( "user.home" ) ) );
        String cfg = env.get( "XDG_CONFIG_HOME" );
        Path configDir = ( cfg != null && !cfg.isBlank() ? Path.of( cfg ) : home.resolve( ".config" ) ).resolve( "pkdesktop" );
        TypeLoader.load();
        try (HostClient host = HostClient.connectWithRetry( DESKTOP_NAME, 10_000 )) {
            SessionModule s = new SessionModule( host, env, home, configDir );
            s.start( configDir, autostart );
            try {
                host.run();
            } finally {
                s.stop();
            }
        }
    }

    private void start(Path configDir, boolean autostart) throws IOException {
        dialogs = new Dialogs( host, texts );
        SessionTools.exportEnvironment();
        UiSettings.apply( host );
        WmSettings.apply( host );
        ShellUi.apply( host, texts, settings );
        zoom.restore();
        restoreWallpaper();
        WmPolicy.start( host, "keys-session.xml", Map.of( "session", this::sessionAction ) );
        String data = env.get( "XDG_DATA_HOME" );
        Path dataHome = data != null && !data.isBlank() ? Path.of( data ) : home.resolve( ".local/share" );
        folders = new FolderDesktop( host, FolderDesktop.desktopDirOf( env, home ), dataHome, configDir.resolve( "positions.properties" ), env, locale, dialogs, texts, settings,
                new FolderDesktop.Services() {
                    @Override
                    public List<AppEntries.Entry> apps() {
                        synchronized (SessionModule.this) {
                            return installed;
                        }
                    }

                    @Override
                    public void setWallpaper(Path image) { SessionModule.this.setWallpaper( image ); }
                } );
        host.ui().onMenuAction( this::menuAction );
        desktopHandlers();
        folders.start();
        appWatcher = new DirWatcher( p -> refreshStartMenu(), 800 );
        for (Path dir : AppEntries.applicationDirs( env, home )) {
            appWatcher.watch( dir, true );
            if (java.nio.file.Files.isDirectory( dir )) {
                try (var sub = java.nio.file.Files.list( dir )) {
                    for (Path d : (Iterable<Path>) sub.filter( java.nio.file.Files::isDirectory )::iterator) appWatcher.watch( d, true );
                } catch (IOException ex) {
                    // subfolders are not watched
                }
            }
        }
        refreshStartMenu();
        if (autostart && !"0".equals( env.get( "PKSESSION_AUTOSTART" ) )) {
            startServices();
            startAutostart();
        }
    }

    /** Background services the programs expect: a notification daemon and a polkit agent. */
    private void startServices() {
        Thread t = new Thread( () -> {
            SessionTools.ensureNotificationDaemon( launchEnv( env ) );
            SessionTools.ensurePolkitAgent( launchEnv( env ) );
            SessionTools.ensureClipboardManager( launchEnv( env ) );
        }, "session-services" );
        t.setDaemon( true );
        t.start();
    }

    private void desktopHandlers() {
        host.desktop().onBackgroundMenu( a -> {
            if (a.id().startsWith( "zoom:" )) {
                switch (a.id().substring( 5 )) {
                    case "in" -> zoom.step( 1 );
                    case "out" -> zoom.step( -1 );
                    default -> zoom.reset();
                }
            } else if (a.id().startsWith( "wallpaper:" )) {
                if (a.id().equals( "wallpaper:reset" )) resetWallpaper(); else chooseWallpaper();
            } else {
                folders.background( a );
            }
        } );
        host.desktop().onIconZoom( d -> zoom.step( d > 0 ? 1 : -1 ) );
    }

    private void stop() {
        if (folders != null) folders.close();
        if (appWatcher != null) appWatcher.close();
    }

    // --- the Start menu ---

    /** Reads the installed programs again and sends the menu. */
    private synchronized void refreshStartMenu() {
        List<AppEntries.Entry> entries = AppEntries.scan( AppEntries.applicationDirs( env, home ), DESKTOP_NAME, locale );
        java.text.Collator collator = java.text.Collator.getInstance( locale );
        entries.sort( ( a, b ) -> collator.compare( a.name(), b.name() ) );
        installed = List.copyOf( entries );
        Map<String, List<AppEntries.Entry>> byCategory = new LinkedHashMap<>();
        for (String c : AppEntries.mainCategories()) byCategory.put( c, new ArrayList<>() );
        byCategory.put( "Other", new ArrayList<>() );
        for (AppEntries.Entry e : entries) byCategory.get( AppEntries.mainCategory( e ) ).add( e );
        apps.clear();
        List<Map<String, Object>> menu = new ArrayList<>();
        for (Map.Entry<String, List<AppEntries.Entry>> c : byCategory.entrySet()) {
            if (c.getValue().isEmpty()) continue;
            List<Map<String, Object>> items = new ArrayList<>();
            for (AppEntries.Entry e : c.getValue()) {
                String id = "app:" + e.id();
                apps.put( id, e );
                items.add( Menu.withIcon( Menu.item( id, e.name() ), iconRef( e.icon(), "application-x-executable" ) ) );
            }
            menu.add( Menu.withIcon( Menu.submenu( texts.text( "session.category." + c.getKey() ), items ), "theme:" + CATEGORY_ICONS.get( c.getKey() ) ) );
        }
        if (!menu.isEmpty()) menu.add( Menu.separator() );
        menu.add( Menu.withIcon( Menu.item( "home", texts.text( "session.home" ) ), "theme:user-home" ) );
        menu.add( Menu.separator() );
        menu.add( Menu.withIcon( Menu.item( "power:run", texts.text( "session.run" ) ), "theme:system-run" ) );
        menu.add( Menu.withIcon( Menu.item( "power:lock", texts.text( "session.lock" ) ), "theme:system-lock-screen" ) );
        menu.add( Menu.withIcon( Menu.action( "shutdown", texts.text( "session.end" ) ), "theme:system-log-out" ) );
        menu.add( Menu.withIcon( Menu.item( "power:suspend", texts.text( "session.suspend" ) ), "theme:system-suspend" ) );
        menu.add( Menu.withIcon( Menu.item( "power:reboot", texts.text( "session.reboot" ) ), "theme:system-reboot" ) );
        menu.add( Menu.withIcon( Menu.item( "power:poweroff", texts.text( "session.poweroff" ) ), "theme:system-shutdown" ) );
        host.ui().setStartMenu( menu );
    }

    private synchronized void menuAction(String id) {
        if (id.equals( "home" )) {
            String err = FileOps.openFolder( home, launchEnv( env ) );
            if (err != null) System.err.println( "Opening the home folder failed: " + err );
            return;
        }
        if (id.startsWith( "power:" )) {
            powerAction( id.substring( 6 ) );
            return;
        }
        AppEntries.Entry e = apps.get( id );
        if (e == null) return;
        String err = AppEntries.launch( e, List.of(), launchEnv( env ) );
        if (err != null) System.err.println( "Starting the program failed (" + e.name() + "): " + err );
    }

    // --- power, commands and shortcut actions ---

    /** Power management: lock and suspend at once, restart and shutdown after confirmation. */
    private void powerAction(String action) {
        switch (action) {
            case "run" -> runDialog();
            case "lock", "suspend" -> report( SessionTools.perform( action, launchEnv( env ) ) );
            case "reboot", "poweroff" -> dialogs.message( texts.text( "session.confirm_title" ), texts.text( "session.confirm_" + action ), "question", List.of( "yes", "no" ), r -> {
                if (r.equals( "yes" )) report( SessionTools.perform( action, launchEnv( env ) ) );
            } );
            default -> { }
        }
    }

    /** The shortcut's {@code session} action (spec/keys-session.xml). */
    private void sessionAction(String arg) {
        synchronized (this) {
            switch (arg) {
                case "run" -> runDialog();
                case "terminal" -> report( AppEntries.openTerminal( home, launchEnv( env ) ) );
                case "files" -> report( FileOps.openFolder( home, launchEnv( env ) ) );
                default -> {
                    if (SessionTools.known( arg )) report( SessionTools.perform( arg, launchEnv( env ) ) );
                    else System.err.println( "Unknown session action: " + arg );
                }
            }
        }
    }

    private void report(String error) {
        if (error != null) dialogs.message( texts.text( "session.error_title" ), error, "error", List.of( "ok" ), r -> { } );
    }

    /** Alt+F2: asks for a command (or a program's name) and runs it in the home folder. */
    private void runDialog() {
        dialogs.prompt( texts.text( "session.run" ).replace( "…", "" ), texts.text( "session.run_prompt" ), "", answer -> {
            if (answer == null || answer.isBlank()) return;
            synchronized (this) {
                String a = answer.strip();
                for (AppEntries.Entry e : installed) {
                    if (e.name().equalsIgnoreCase( a )) {
                        report( AppEntries.launch( e, List.of(), launchEnv( env ) ) );
                        return;
                    }
                }
                report( AppEntries.run( List.of( "/bin/sh", "-c", a ), home.toString(), launchEnv( env ) ) );
            }
        } );
    }

    // --- wallpaper ---

    private void chooseWallpaper() {
        dialogs.prompt( texts.text( "session.wallpaper_choose" ).replace( "…", "" ), texts.text( "session.wallpaper_prompt" ), settings.get( "wallpaper" ) == null ? "" : settings.get( "wallpaper" ), answer -> {
            if (answer == null || answer.isBlank()) return;
            String a = answer.strip();
            if (a.startsWith( "~/" )) a = home + a.substring( 1 );
            setWallpaper( Path.of( a ) );
        } );
    }

    /** Changes the wallpaper: the image is copied to the host's cache (the host reads images by name) and the choice is remembered. */
    private synchronized void setWallpaper(Path image) {
        String name = image.getFileName() == null ? "" : image.getFileName().toString().toLowerCase( Locale.ROOT );
        String ext = name.contains( "." ) ? name.substring( name.lastIndexOf( '.' ) + 1 ) : "";
        if (!java.util.Set.of( "png", "jpg", "jpeg", "gif", "bmp", "webp" ).contains( ext ) || !java.nio.file.Files.isRegularFile( image )) {
            report( texts.text( "session.wallpaper_bad", "name", image.toString() ) );
            return;
        }
        try {
            Path dir = Path.of( host.cacheDir(), "wallpapers" );
            java.nio.file.Files.createDirectories( dir );
            try (var old = java.nio.file.Files.list( dir )) {
                for (Path p : (Iterable<Path>) old.filter( x -> x.getFileName().toString().startsWith( "wallpaper-" ) || x.getFileName().toString().startsWith( "taustakuva-" ) )::iterator) java.nio.file.Files.deleteIfExists( p );
            }
            String file = "wallpaper-" + System.currentTimeMillis() + "." + ext;
            java.nio.file.Files.copy( image, dir.resolve( file ) );
            host.ui().setTheme( Map.of( "wallpaper", Map.of( "type", "image", "file", file, "mode", "fill" ) ) );
            settings.set( "wallpaper", image.toAbsolutePath().toString() );
        } catch (IOException ex) {
            report( texts.text( "session.wallpaper_bad", "name", image + ": " + ex.getMessage() ) );
        }
    }

    private synchronized void resetWallpaper() {
        host.ui().setTheme( Map.of( "wallpaper", Map.of( "type", "gradient" ) ) );
        settings.set( "wallpaper", null );
    }

    private void restoreWallpaper() {
        String w = settings.get( "wallpaper" );
        if (w != null && java.nio.file.Files.isRegularFile( Path.of( w ) )) setWallpaper( Path.of( w ) );
    }

    private void startAutostart() {
        for (AppEntries.Entry e : AppEntries.autostart( env, home, DESKTOP_NAME, locale )) {
            String err = AppEntries.launch( e, List.of(), launchEnv( env ) );
            if (err != null) System.err.println( "Autostart failed (" + e.name() + "): " + err );
        }
    }

    // --- helpers ---

    /** The variables added to the environment of the programs started: the programs know they are in PKDesktop. */
    static Map<String, String> launchEnv(Map<String, String> env) {
        Map<String, String> m = new HashMap<>();
        m.put( "XDG_CURRENT_DESKTOP", DESKTOP_NAME );
        m.put( "XDG_SESSION_DESKTOP", DESKTOP_NAME );
        m.put( "_JAVA_AWT_WM_NONREPARENTING", "1" );   // Java/Swing programs (e.g. NetBeans) do not know the window manager and would leave the window's content empty
        return m;
    }

    /** The host's icon reference: an absolute path {@code path:}, an icon theme name {@code theme:}, otherwise the given default name. */
    static String iconRef(String icon, String fallbackTheme) {
        if (icon != null && icon.startsWith( "/" ) && java.nio.file.Files.isRegularFile( Path.of( icon ) )) return "path:" + icon;
        if (icon != null && ICON_NAME.matcher( icon ).matches()) return "theme:" + icon;
        return "theme:" + fallbackTheme;
    }
}
