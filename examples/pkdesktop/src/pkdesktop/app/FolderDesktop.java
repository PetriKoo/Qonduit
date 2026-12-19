package pkdesktop.app;

import java.io.IOException;
import java.io.Reader;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Collator;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import qonduit.client.DesktopApi;
import qonduit.client.HostClient;
import qonduit.client.Menu;

/**
 * Tavallinen työpöytä: työpöytäkansion ({@code XDG_DESKTOP_DIR}, esim. ~/Työpöytä) tiedostot, kansiot ja {@code .desktop}-ohjelmat ovat työpöydän ikoneita, ja ne toimivat:
 * kaksoisklikkaus avaa oletusohjelmalla, kansio avautuu ikkunaksi (sisältö luetaan vasta avattaessa), nimeäminen, poisto roskakoriin, raahaus siirtää
 * (Ctrl kopioi), tiedostonhallinnasta pudotetut tiedostot kopioituvat ja "Uusi ..." luo tiedoston tai kansion. Levyn muutokset näkyvät heti (inotify).
 * Ikonien paikat tallentuvat tiedostoon {@code positions.properties}.
 *
 * <p>Kaikki julkiset käsittelijät ovat synkronoituja: isännän tapahtumat ja levyn seuranta tulevat eri säikeistä.
 *
 * @author petri
 */
final class FolderDesktop {

    static final String T_FILE = "tiedosto";
    static final String T_FOLDER = "kansio";
    static final String T_APP = "sovellus";
    static final String T_IMAGE = "kuva";
    static final String T_TRASH = "roskakori";
    static final String T_TRASHED = "roskattu";
    static final String T_VOLUME = "levy";
    static final String T_MONITOR = "naytto";   // piilotettu säiliö, jonka sisältö on muun kuin päänäytön oma työpöytä
    private static final java.util.Set<String> IMAGE_EXT = java.util.Set.of( "png", "jpg", "jpeg", "gif", "bmp", "webp" );

    /** Yksi levyn tiedosto tai kansio työpöydällä; {@code app} on null, ellei se ole {@code .desktop}-ohjelma. */
    private static final class Node {
        final String id;
        Path path;
        final boolean dir;
        final AppEntries.Entry app;
        final String special;   // null, "trash" (roskakori) tai "volume" (liitetty levy)
        String device = "";     // levyn laitetiedosto (irrotusta varten)

        Node(String id, Path path, boolean dir, AppEntries.Entry app, String special) {
            this.id = id;
            this.path = path;
            this.dir = dir;
            this.app = app;
            this.special = special;
        }
    }

    private String typeOf(Node n) {
        if ("trash".equals( n.special )) return T_TRASH;
        if ("volume".equals( n.special )) return T_VOLUME;
        if ("monitor".equals( n.special )) return T_MONITOR;
        if (inTrash( n.path )) return T_TRASHED;
        if (n.dir) return T_FOLDER;
        if (n.app != null) return T_APP;
        String name = n.path.getFileName().toString().toLowerCase( Locale.ROOT );
        int dot = name.lastIndexOf( '.' );
        return dot >= 0 && IMAGE_EXT.contains( name.substring( dot + 1 ) ) ? T_IMAGE : T_FILE;
    }

    private boolean inTrash(Path p) { return trashFiles.equals( p.getParent() ); }

    /** SessionModulen tarjoamat palvelut työpöydälle. */
    interface Services {
        /** Asennetut ohjelmat ("Avaa ohjelmalla"). */
        List<AppEntries.Entry> apps();

        /** Vaihtaa taustakuvan. */
        void setWallpaper(Path image);
    }

    private final HostClient host;
    private final DesktopApi desk;
    private final Path desktopDir;
    private final Path dataHome;
    private final Path trashFiles;
    private final Path trashInfo;
    private final Map<String, String> env;
    private final Locale locale;
    private final Dialogs dialogs;
    private final ScreenSettings texts;
    private final ShellSettings settings;
    private final Services services;
    private final Positions positions;
    private final DirWatcher watcher;
    private final Collator collator;
    private final java.util.concurrent.ExecutorService ops = java.util.concurrent.Executors.newSingleThreadExecutor( r -> {
        Thread t = new Thread( r, "folderdesktop-ops" );
        t.setDaemon( true );
        return t;
    } );
    private final java.util.concurrent.ScheduledExecutorService poller = java.util.concurrent.Executors.newSingleThreadScheduledExecutor( r -> {
        Thread t = new Thread( r, "folderdesktop-volumes" );
        t.setDaemon( true );
        return t;
    } );

    private final Map<String, Node> byId = new HashMap<>();
    private final Map<Path, Node> byPath = new HashMap<>();
    private final Set<Path> filled = new HashSet<>();   // kansiot, joiden sisältö on isännällä (työpöytä aina)
    private final Map<Path, String> volumes = new LinkedHashMap<>();   // liitetyt levyt: liitoskohta -> laite
    private final Map<String, Node> monitorRoots = new HashMap<>();   // näytön nimi -> sen työpöytäsäiliö (muut kuin päänäyttö)
    private boolean primaryRestored;
    private Node trashNode;
    private boolean trashFull;
    private boolean showHidden;
    private int counter = 1;

    FolderDesktop(HostClient host, Path desktopDir, Path dataHome, Path positionsFile, Map<String, String> env, Locale locale, Dialogs dialogs, ScreenSettings texts,
                  ShellSettings settings, Services services) throws IOException {
        this.host = host;
        this.desk = host.desktop();
        this.desktopDir = desktopDir.toAbsolutePath().normalize();
        this.dataHome = dataHome;
        this.trashFiles = dataHome.resolve( "Trash" ).resolve( "files" ).toAbsolutePath().normalize();
        this.trashInfo = dataHome.resolve( "Trash" ).resolve( "info" ).toAbsolutePath().normalize();
        this.env = env;
        this.locale = locale;
        this.dialogs = dialogs;
        this.texts = texts;
        this.settings = settings;
        this.services = services;
        this.showHidden = settings.flag( "desktop.hidden" );
        this.positions = new Positions( positionsFile );
        this.collator = Collator.getInstance( locale );
        this.watcher = new DirWatcher( this::onDiskChange, 300 );
    }

    // --- työpöytäkansion löytäminen ---

    /** Työpöytäkansio: {@code XDG_DESKTOP_DIR} tiedostosta {@code $XDG_CONFIG_HOME/user-dirs.dirs}, muuten {@code ~/Desktop}. */
    static Path desktopDirOf(Map<String, String> env, Path home) {
        String cfg = env.get( "XDG_CONFIG_HOME" );
        Path config = cfg != null && !cfg.isBlank() ? Path.of( cfg ) : home.resolve( ".config" );
        Path file = config.resolve( "user-dirs.dirs" );
        if (Files.isRegularFile( file )) {
            try {
                for (String line : Files.readAllLines( file, StandardCharsets.UTF_8 )) {
                    String l = line.strip();
                    if (!l.startsWith( "XDG_DESKTOP_DIR=" )) continue;
                    String v = l.substring( "XDG_DESKTOP_DIR=".length() ).strip();
                    if (v.length() >= 2 && v.startsWith( "\"" ) && v.endsWith( "\"" )) v = v.substring( 1, v.length() - 1 );
                    v = v.replace( "\\\"", "\"" ).replace( "\\\\", "\\" );
                    v = v.replace( "$HOME", home.toString() );
                    if (v.startsWith( "/" )) return Path.of( v );
                }
            } catch (IOException ex) {
                System.err.println( "user-dirs.dirs ei luettavissa: " + ex.getMessage() );
            }
        }
        return home.resolve( "Desktop" );
    }

    // --- käynnistys ---

    synchronized void start() {
        for (Path p : List.of( desktopDir, trashFiles, trashInfo )) {
            try {
                Files.createDirectories( p );
            } catch (IOException ex) {
                System.err.println( "Kansiota ei voitu luoda (" + p + "): " + ex.getMessage() );
            }
        }
        defineTypes();
        desk.onOpen( this::open );
        desk.onContainerOpen( this::containerOpen );
        desk.onDrop( this::drop );
        desk.onDeleteRequests( this::delete );
        desk.onRenameRequest( this::rename );
        desk.onFilesDropped( this::filesDropped );
        desk.onBackgroundFilesDropped( this::backgroundFilesDropped );
        desk.onCreateRequest( this::create );
        desk.onItemMenu( this::itemMenu );
        desk.onClipboardRequest( this::clipboard );
        desk.onMonitors( this::monitors );
        desk.acceptFilesOnDesktop( true );
        sendDesktopMenu();
        watcher.watch( desktopDir, false );
        watcher.watch( trashFiles, false );
        filled.add( desktopDir );
        addTrash();
        sync( desktopDir );
        poller.scheduleWithFixedDelay( this::pollVolumes, 0, 2, java.util.concurrent.TimeUnit.SECONDS );
    }

    void close() {
        watcher.close();
        poller.shutdownNow();
        ops.shutdownNow();
    }

    // --- tyypit ja valikot ---

    private void defineTypes() {
        for (String t : List.of( T_FILE, T_IMAGE, T_APP, T_FOLDER, T_TRASH, T_TRASHED, T_VOLUME, T_MONITOR )) define( t );
    }

    private boolean isContainer(String type) { return type.equals( T_FOLDER ) || type.equals( T_TRASH ) || type.equals( T_VOLUME ) || type.equals( T_MONITOR ); }

    private void define(String type) {
        DesktopApi.TypeBuilder b = desk.type( type ).label( texts.text( "session.type." + type ) ).icon( "subprogram.png" );
        List<Map<String, Object>> m = new ArrayList<>();
        switch (type) {
            case T_TRASH -> {
                m.add( Menu.item( "open", texts.text( "session.open" ) ) );
                m.add( Menu.item( "emptytrash", texts.text( "session.empty_trash" ) ) );
            }
            case T_TRASHED -> {
                m.add( Menu.item( "restore", texts.text( "session.restore" ) ) );
                m.add( Menu.item( "purge", texts.text( "session.purge" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "props", texts.text( "session.props" ) ) );
            }
            case T_VOLUME -> {
                m.add( Menu.item( "open", texts.text( "session.open" ) ) );
                m.add( Menu.item( "eject", texts.text( "session.eject" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "props", texts.text( "session.props" ) ) );
            }
            case T_FOLDER -> {
                m.add( Menu.item( "open", texts.text( "session.open" ) ) );
                m.add( Menu.item( "inmanager", texts.text( "session.in_manager" ) ) );
                m.add( Menu.item( "terminal", texts.text( "session.terminal_here" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "rename", texts.text( "session.rename" ) ) );
                m.add( Menu.item( "delete", texts.text( "session.trash" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "props", texts.text( "session.props" ) ) );
            }
            case T_APP -> {
                m.add( Menu.item( "open", texts.text( "session.open" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "rename", texts.text( "session.rename" ) ) );
                m.add( Menu.item( "delete", texts.text( "session.trash" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "props", texts.text( "session.props" ) ) );
            }
            default -> {
                m.add( Menu.item( "open", texts.text( "session.open" ) ) );
                m.add( Menu.item( "openwith", texts.text( "session.open_with" ) ) );
                if (type.equals( T_IMAGE )) m.add( Menu.item( "wallpaper", texts.text( "session.set_wallpaper" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "rename", texts.text( "session.rename" ) ) );
                m.add( Menu.item( "delete", texts.text( "session.trash" ) ) );
                m.add( Menu.separator() );
                m.add( Menu.item( "props", texts.text( "session.props" ) ) );
            }
        }
        b.menu( m );
        if (isContainer( type )) {
            b.container().acceptsFiles();
            b.backgroundMenu( backgroundMenu( type ) );
        }
        if (type.equals( T_FILE ) || type.equals( T_FOLDER )) b.creatable();
        if (type.equals( T_APP )) b.acceptsFiles();
        b.define();
    }

    /** Säiliön tyhjän kohdan valikko (ilman luontikohtia, jotka isäntä lisää tyypeistä). */
    private List<Map<String, Object>> backgroundMenu(String type) {
        List<Map<String, Object>> m = new ArrayList<>();
        if (T_TRASH.equals( type )) {
            m.add( Menu.item( "emptytrash", texts.text( "session.empty_trash" ) ) );
            m.add( Menu.separator() );
            m.add( Menu.item( "refresh", texts.text( "session.refresh" ) ) );
            return m;
        }
        m.add( Menu.item( "arrange:name", texts.text( "arrange.name" ) ) );
        m.add( Menu.item( "arrange:type", texts.text( "arrange.type" ) ) );
        m.add( Menu.item( "arrange:auto", texts.text( "arrange.auto" ) ) );
        m.add( Menu.separator() );
        m.add( Menu.item( "paste", texts.text( "session.paste" ) ) );
        m.add( Menu.item( "refresh", texts.text( "session.refresh" ) ) );
        m.add( Menu.item( "hidden", texts.text( showHidden ? "session.hide_hidden" : "session.show_hidden" ) ) );
        m.add( Menu.separator() );
        m.add( Menu.item( "terminal", texts.text( "session.terminal" ) ) );
        DesktopApi.Monitors ms = desk.monitors();
        if (ms.list().size() > 1) {   // usealla näytöllä päänäytön valinta
            m.add( Menu.separator() );
            for (DesktopApi.Monitor mo : ms.list()) {
                if (!mo.primary()) m.add( Menu.item( "primary:" + mo.name(), texts.text( "session.make_primary", "name", mo.name() ) ) );
            }
        }
        return m;
    }

    private void sendDesktopMenu() {
        List<Map<String, Object>> menu = backgroundMenu( null );
        menu.add( Menu.item( "wallpaper:choose", texts.text( "session.wallpaper_choose" ) ) );
        menu.add( Menu.item( "wallpaper:reset", texts.text( "session.wallpaper_reset" ) ) );
        menu.add( Menu.separator() );
        menu.add( Menu.item( "zoom:in", texts.text( "session.zoom_in" ) ) );
        menu.add( Menu.item( "zoom:out", texts.text( "session.zoom_out" ) ) );
        menu.add( Menu.item( "zoom:reset", texts.text( "session.zoom_reset" ) ) );
        desk.setDesktopMenu( menu );
    }

    // --- levyn ja isännän tilan täsmäytys ---

    private String containerId(Path dir) {
        if (dir.equals( desktopDir )) return DesktopApi.DESKTOP;
        Node n = byPath.get( dir );
        return n == null ? null : n.id;
    }

    private void onDiskChange(Path dir) {
        synchronized (this) {
            refreshDir( dir );
        }
    }

    /** Täsmäyttää kansion ja päivittää roskakorin ikonin, jos kyse on roskakorista. */
    private void refreshDir(Path dir) {
        sync( dir );
        if (dir.equals( trashFiles )) updateTrash();
    }

    /** Täsmäyttää isännän kansion sisällön levyn kanssa: poistuneet pois, uudet mukaan. Avaamaton kansio ohitetaan. */
    private void sync(Path dir) {
        if (!filled.contains( dir )) return;
        String parentId = containerId( dir );
        if (parentId == null) return;
        Map<Path, Boolean> now = new LinkedHashMap<>();
        List<Path> listed = new ArrayList<>();
        try (DirectoryStream<Path> ds = Files.newDirectoryStream( dir )) {
            for (Path p : ds) if (showHidden || !p.getFileName().toString().startsWith( "." )) listed.add( p );
        } catch (IOException ex) {
            // kansio poistui tai ei ole luettavissa: sisältö on tyhjä
        }
        listed.sort( Comparator.comparing( p -> p.getFileName().toString(), collator ) );
        for (Path p : listed) now.put( p, Files.isDirectory( p ) );
        for (Node n : new ArrayList<>( byPath.values() )) {
            if (n.special != null || !dir.equals( n.path.getParent() )) continue;
            Boolean isDir = now.get( n.path );
            if (isDir == null || isDir != n.dir) removeNode( n );
        }
        for (Map.Entry<Path, Boolean> e : now.entrySet()) {
            if (!byPath.containsKey( e.getKey() )) addNode( e.getKey(), e.getValue(), parentId );
        }
    }

    private void addNode(Path p, boolean dir, String parentId) {
        String fileName = p.getFileName().toString();
        AppEntries.Entry app = !dir && fileName.endsWith( ".desktop" ) && !inTrash( p ) ? AppEntries.parse( p, fileName, locale ) : null;
        Node n = new Node( "n" + counter++, p, dir, app, null );
        byId.put( n.id, n );
        byPath.put( p, n );
        int[] pos = inTrash( p ) ? null : positions.get( p );
        desk.add( n.id, parentId, typeOf( n ), app != null ? app.name() : fileName, pos == null ? null : pos[0], pos == null ? null : pos[1], iconOf( n ), tooltipOf( n ) );
    }

    private void removeNode(Node n) {
        desk.remove( n.id );   // isäntä poistaa alipuun
        for (Node x : new ArrayList<>( byPath.values() )) {
            if (x.path.startsWith( n.path )) {
                byId.remove( x.id );
                byPath.remove( x.path );
                filled.remove( x.path );
                positions.remove( x.path );
            }
        }
        watcher.unwatchTree( n.path );
    }

    private String iconOf(Node n) {
        if (n.app != null) return SessionModule.iconRef( n.app.icon(), "application-x-executable" );
        if ("volume".equals( n.special )) return "theme:drive-removable-media";
        return FileOps.iconFor( n.path, n.dir );
    }

    private String tooltipOf(Node n) {
        if (n.app != null) {
            String t = n.app.comment().isBlank() ? n.app.genericName() : n.app.comment();
            return t.isBlank() ? n.app.name() : n.app.name() + "\n" + t;
        }
        if (n.dir) return n.path.toString();
        try {
            String when = LocalDateTime.ofInstant( Files.getLastModifiedTime( n.path ).toInstant(), ZoneId.systemDefault() ).format( DateTimeFormatter.ofPattern( "d.M.yyyy HH:mm" ) );
            return n.path.getFileName() + "\n" + texts.text( "session.size" ) + " " + FileOps.sizeText( Files.size( n.path ) ) + "\n" + texts.text( "session.modified" ) + " " + when;
        } catch (IOException ex) {
            return n.path.getFileName().toString();
        }
    }

    // --- usean näytön työpöydät ---

    /**
     * Näytöt muuttuivat: jokaisella muulla kuin päänäytöllä on oma työpöytänsä (piilotettu säiliö, jonka sisältö on kansio
     * {@code <työpöytäkansio>/.PKDesktop/monitor-<nimi>}); päänäytöllä on juurityöpöytä. Päänäyttö muistetaan asetuksissa.
     */
    private synchronized void monitors(DesktopApi.Monitors ms) {
        String saved = settings.get( "primary.monitor" );
        if (!primaryRestored) {
            primaryRestored = true;
            if (saved != null && !saved.equals( ms.primary() ) && ms.list().stream().anyMatch( m -> m.name().equals( saved ) )) {
                desk.setPrimaryMonitor( saved );   // tallennettu päänäyttö: isäntä ilmoittaa muutoksen, ja työpöydät rakennetaan silloin
                return;
            }
        }
        Set<String> want = new java.util.LinkedHashSet<>();
        if (ms.list().size() > 1) for (DesktopApi.Monitor m : ms.list()) if (!m.primary()) want.add( m.name() );
        for (String name : new ArrayList<>( monitorRoots.keySet() )) if (!want.contains( name )) dropMonitorRoot( name );
        for (String name : want) if (!monitorRoots.containsKey( name )) addMonitorRoot( name );
        for (String t : List.of( T_FOLDER, T_VOLUME, T_MONITOR )) define( t );   // päänäytön valintakohdat valikoihin
        sendDesktopMenu();
    }

    private void addMonitorRoot(String name) {
        Path dir = desktopDir.resolve( ".PKDesktop" ).resolve( "monitor-" + name.replaceAll( "[^A-Za-z0-9._-]", "_" ) );
        try {
            Files.createDirectories( dir );
        } catch (IOException ex) {
            System.err.println( "Näytön työpöytäkansiota ei voitu luoda (" + dir + "): " + ex.getMessage() );
            return;
        }
        Node n = new Node( "n" + counter++, dir, true, null, "monitor" );
        byId.put( n.id, n );
        byPath.put( dir, n );
        monitorRoots.put( name, n );
        desk.addHidden( n.id, DesktopApi.DESKTOP, T_MONITOR, name );
        desk.setMonitorDesktop( name, n.id );
        filled.add( dir );
        watcher.watch( dir, false );
        sync( dir );
    }

    private void dropMonitorRoot(String name) {
        Node n = monitorRoots.remove( name );
        if (n == null) return;
        desk.setMonitorDesktop( name, "" );
        removeNode( n );   // isäntä poistaa säiliön ja sen sisällön; kansio levyllä säilyy
    }

    // --- roskakori ---

    private void addTrash() {
        trashNode = new Node( "n" + counter++, trashFiles, true, null, "trash" );
        byId.put( trashNode.id, trashNode );
        byPath.put( trashFiles, trashNode );
        trashFull = trashCount() > 0;
        int[] pos = positions.get( trashFiles );
        desk.add( trashNode.id, DesktopApi.DESKTOP, T_TRASH, texts.text( "session.trash_name" ), pos == null ? null : pos[0], pos == null ? null : pos[1],
                trashFull ? "theme:user-trash-full" : "theme:user-trash", trashTooltip() );
    }

    private int trashCount() {
        try (DirectoryStream<Path> ds = Files.newDirectoryStream( trashFiles )) {
            int n = 0;
            for (Path ignored : ds) n++;
            return n;
        } catch (IOException ex) {
            return 0;
        }
    }

    private String trashTooltip() {
        int n = trashCount();
        return texts.text( "session.trash_name" ) + "\n" + texts.text( n == 0 ? "session.trash_empty" : "session.trash_items", "count", String.valueOf( n ) );
    }

    private void updateTrash() {
        boolean full = trashCount() > 0;
        if (full != trashFull) {
            trashFull = full;
            desk.setIcon( trashNode.id, full ? "theme:user-trash-full" : "theme:user-trash" );
        }
        desk.setTooltip( trashNode.id, trashTooltip() );
    }

    /** Alkuperäinen sijainti roskakorin {@code .trashinfo}-tiedostosta (null, jos ei saatavilla). */
    private Path originalPath(Path trashed) {
        try {
            for (String line : Files.readAllLines( trashInfo.resolve( trashed.getFileName() + ".trashinfo" ), StandardCharsets.UTF_8 )) {
                if (line.startsWith( "Path=" )) {
                    String v = java.net.URLDecoder.decode( line.substring( 5 ).strip().replace( "+", "%2B" ), StandardCharsets.UTF_8 );
                    return Path.of( v ).isAbsolute() ? Path.of( v ) : trashFiles.getParent().getParent().getParent().resolve( v );
                }
            }
        } catch (IOException | RuntimeException ex) {
            // ei tietoja
        }
        return null;
    }

    private void restore(List<Node> nodes) {
        Set<Path> touched = new HashSet<>();
        String failure = null;
        for (Node n : nodes) {
            Path orig = originalPath( n.path );
            Path dir = orig != null && orig.getParent() != null ? orig.getParent() : desktopDir;
            String name = orig != null ? orig.getFileName().toString() : n.path.getFileName().toString();
            try {
                Files.createDirectories( dir );
                Path target = FileOps.uniqueTarget( dir, name );
                Files.move( n.path, target );
                Files.deleteIfExists( trashInfo.resolve( n.path.getFileName() + ".trashinfo" ) );
                touched.add( dir );
            } catch (IOException ex) {
                failure = texts.text( "session.restore_failed", "name", n.path.getFileName().toString(), "error", String.valueOf( ex.getMessage() ) );
            }
        }
        touched.add( trashFiles );
        for (Path p : touched) refreshDir( p );
        if (failure != null) error( failure );
    }

    private void purge(List<Path> paths) {
        async( failures -> {
            for (Path p : paths) {
                try {
                    FileOps.deleteTree( p );
                    Files.deleteIfExists( trashInfo.resolve( p.getFileName() + ".trashinfo" ) );
                } catch (IOException ex) {
                    failures.add( texts.text( "session.purge_failed", "name", p.getFileName().toString(), "error", String.valueOf( ex.getMessage() ) ) );
                }
            }
            return Set.of( trashFiles );
        } );
    }

    private void emptyTrash() {
        if (trashCount() == 0) return;
        dialogs.message( texts.text( "session.confirm_title" ), texts.text( "session.empty_confirm" ), "warning", List.of( "yes", "no" ), r -> {
            if (!r.equals( "yes" )) return;
            synchronized (this) {
                List<Path> all = new ArrayList<>();
                try (DirectoryStream<Path> ds = Files.newDirectoryStream( trashFiles )) {
                    for (Path p : ds) all.add( p );
                } catch (IOException ex) {
                    // ei sisältöä
                }
                purge( all );
            }
        } );
    }

    // --- liitetyt levyt ---

    private void pollVolumes() {
        Map<Path, String> now = readMounts();
        synchronized (this) {
            for (Path gone : new ArrayList<>( volumes.keySet() )) {
                if (!now.containsKey( gone )) {
                    volumes.remove( gone );
                    Node n = byPath.get( gone );
                    if (n != null) removeNode( n );
                }
            }
            for (Map.Entry<Path, String> e : now.entrySet()) {
                if (volumes.containsKey( e.getKey() )) continue;
                volumes.put( e.getKey(), e.getValue() );
                Node n = new Node( "n" + counter++, e.getKey(), true, null, "volume" );
                n.device = e.getValue();
                byId.put( n.id, n );
                byPath.put( n.path, n );
                int[] pos = positions.get( n.path );
                desk.add( n.id, DesktopApi.DESKTOP, T_VOLUME, e.getKey().getFileName().toString(), pos == null ? null : pos[0], pos == null ? null : pos[1], iconOf( n ), e.getKey().toString() );
            }
        }
    }

    /** Käyttäjän liitetyt levyt ({@code /media/<käyttäjä>/*} ja {@code /run/media/<käyttäjä>/*}) tiedostosta {@code /proc/self/mountinfo}: liitoskohta -> laite. */
    private Map<Path, String> readMounts() {
        Map<Path, String> out = new LinkedHashMap<>();
        String user = env.getOrDefault( "USER", System.getProperty( "user.name", "" ) );
        List<String> prefixes = new ArrayList<>();
        String override = env.get( "PKSESSION_MEDIA_PREFIXES" );   // testit
        if (override != null) prefixes.addAll( List.of( override.split( ":" ) ) );
        else prefixes.addAll( List.of( "/media/" + user + "/", "/run/media/" + user + "/" ) );
        String file = env.getOrDefault( "PKSESSION_MOUNTINFO", "/proc/self/mountinfo" );
        try {
            for (String line : Files.readAllLines( Path.of( file ), StandardCharsets.UTF_8 )) {
                String[] f = line.split( " " );
                if (f.length < 10) continue;
                String mp = octal( f[4] );
                boolean ok = false;
                for (String pre : prefixes) if (mp.startsWith( pre ) && mp.indexOf( '/', pre.length() ) < 0 && mp.length() > pre.length()) ok = true;
                if (!ok) continue;
                int dash = java.util.Arrays.asList( f ).indexOf( "-" );
                out.put( Path.of( mp ), dash >= 0 && dash + 2 < f.length ? octal( f[dash + 2] ) : "" );
            }
        } catch (IOException | RuntimeException ex) {
            // mountinfoa ei saatu luettua: ei levyjä
        }
        return out;
    }

    private static String octal(String s) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt( i );
            if (c == '\\' && i + 3 < s.length() + 0 && s.substring( i + 1, i + 4 ).matches( "[0-7]{3}" )) {
                sb.append( (char) Integer.parseInt( s.substring( i + 1, i + 4 ), 8 ) );
                i += 3;
            } else {
                sb.append( c );
            }
        }
        return sb.toString();
    }

    private void eject(Node n) {
        String dev = n.device;
        Path mount = n.path;
        async( failures -> {
            String err = null;
            if (dev.startsWith( "/dev/" ) && AppEntries.executableExists( "udisksctl" )) err = runWait( List.of( "udisksctl", "unmount", "-b", dev ) );
            else if (AppEntries.executableExists( "gio" )) err = runWait( List.of( "gio", "mount", "-u", mount.toString() ) );
            else err = runWait( List.of( "umount", mount.toString() ) );
            if (err != null && AppEntries.executableExists( "gio" ) && dev.startsWith( "/dev/" )) err = runWait( List.of( "gio", "mount", "-u", mount.toString() ) );
            if (err != null) failures.add( texts.text( "session.eject_failed", "name", mount.getFileName().toString(), "error", err ) );
            return Set.of();
        } );
    }

    private static String runWait(List<String> cmd) {
        try {
            Process p = new ProcessBuilder( cmd ).redirectErrorStream( true ).start();
            String out = new String( p.getInputStream().readAllBytes(), StandardCharsets.UTF_8 ).strip();
            return p.waitFor() == 0 ? null : out.isEmpty() ? cmd.get( 0 ) + " epäonnistui" : out;
        } catch (IOException | InterruptedException ex) {
            return String.valueOf( ex.getMessage() );
        }
    }

    // --- taustatyöt ---

    /** Suorittaa tiedostotyön taustalla (iso kopiointi ei jäädytä työpöytää); työ palauttaa täsmäytettävät kansiot ja lisää virheet listaan. */
    private void async(java.util.function.Function<List<String>, Set<Path>> job) {
        try {
            ops.submit( () -> {
                List<String> failures = new ArrayList<>();
                Set<Path> touched;
                try {
                    touched = job.apply( failures );
                } catch (RuntimeException ex) {
                    touched = Set.of();
                    failures.add( String.valueOf( ex ) );
                }
                synchronized (FolderDesktop.this) {
                    for (Path p : touched) refreshDir( p );
                    if (!failures.isEmpty()) error( String.join( "\n", failures ) );
                }
            } );
        } catch (java.util.concurrent.RejectedExecutionException ex) {
            // suljettu
        }
    }

    // --- isännän tapahtumat ---

    private synchronized void containerOpen(String id) {
        Node n = byId.get( id );
        if (n == null || !n.dir) return;
        filled.add( n.path );
        watcher.watch( n.path, false );
        refreshDir( n.path );
    }

    private synchronized void open(String id) {
        Node n = byId.get( id );
        if (n == null || n.dir || inTrash( n.path )) return;
        String err = n.app != null ? AppEntries.launch( n.app, List.of(), SessionModule.launchEnv( env ) ) : FileOps.open( n.path, SessionModule.launchEnv( env ) );
        if (err != null) error( texts.text( "session.open_failed", "name", n.path.getFileName().toString(), "error", err ) );
    }

    private synchronized void delete(List<String> ids) {
        List<Path> toTrash = new ArrayList<>();
        List<Path> toPurge = new ArrayList<>();
        for (String id : ids) {
            Node n = byId.get( id );
            if (n == null || n.special != null) continue;
            if (inTrash( n.path )) toPurge.add( n.path ); else toTrash.add( n.path );
        }
        if (!toTrash.isEmpty()) trashAll( toTrash );
        if (!toPurge.isEmpty()) {
            dialogs.message( texts.text( "session.confirm_title" ), texts.text( "session.purge_confirm", "count", String.valueOf( toPurge.size() ) ), "warning", List.of( "yes", "no" ), r -> {
                if (r.equals( "yes" )) synchronized (this) { purge( toPurge ); }
            } );
        }
    }

    private void trashAll(List<Path> paths) {
        async( failures -> {
            Set<Path> touched = new HashSet<>();
            touched.add( trashFiles );
            for (Path p : paths) {
                try {
                    FileOps.trash( p, dataHome );
                    touched.add( p.getParent() );
                } catch (IOException ex) {
                    failures.add( texts.text( "session.trash_failed", "name", p.getFileName().toString(), "error", String.valueOf( ex.getMessage() ) ) );
                }
            }
            return touched;
        } );
    }

    private synchronized void rename(String id, String name) {
        Node n = byId.get( id );
        if (n == null || n.special != null || inTrash( n.path )) return;
        Path old = n.path;
        Path target;
        try {
            target = FileOps.rename( old, name );
        } catch (IOException ex) {
            error( texts.text( "session.rename_failed", "error", String.valueOf( ex.getMessage() ) ) );
            return;
        }
        if (target.equals( old )) return;
        for (Node x : new ArrayList<>( byPath.values() )) {   // koko alipuun polut vaihtuvat
            if (!x.path.startsWith( old )) continue;
            byPath.remove( x.path );
            if (filled.remove( x.path )) filled.add( target.resolve( old.relativize( x.path ).toString() ) );
            x.path = target.resolve( old.relativize( x.path ).toString() );
            byPath.put( x.path, x );
        }
        positions.moveTree( old, target );
        watcher.unwatchTree( old );
        for (Path f : filled) if (f.startsWith( target )) watcher.watch( f, false );
        if (n.app == null) {
            desk.rename( id, target.getFileName().toString() );
            desk.setIcon( id, iconOf( n ) );
            desk.setTooltip( id, tooltipOf( n ) );
        }
    }

    private synchronized void drop(DesktopApi.Drop d) {
        Node target = d.targetId().equals( DesktopApi.DESKTOP ) ? null : byId.get( d.targetId() );
        if (target == null && !d.targetId().equals( DesktopApi.DESKTOP )) { d.reject(); return; }
        if (target != null && !target.dir) {
            if (target.app == null) { d.reject(); return; }   // tiedosto ohjelman päälle: avaa ohjelmalla
            List<String> files = new ArrayList<>();
            for (DesktopApi.DropItem it : d.items()) {
                Node n = byId.get( it.itemId() );
                if (n != null) files.add( n.path.toString() );
            }
            String err = files.isEmpty() ? null : AppEntries.launch( target.app, files, SessionModule.launchEnv( env ) );
            if (err != null) error( texts.text( "session.open_failed", "name", target.app.name(), "error", err ) );
            d.accept();
            return;
        }
        Path targetDir = target == null ? desktopDir : target.path;
        boolean toTrash = target != null && "trash".equals( target.special );
        boolean any = false;
        String failure = null;
        Set<Path> touched = new HashSet<>();
        touched.add( targetDir );
        List<Path> trashing = new ArrayList<>();
        List<Object[]> copies = new ArrayList<>();   // {lähde, kohdekansio, x, y}
        for (DesktopApi.DropItem it : d.items()) {
            Node n = byId.get( it.itemId() );
            if (n == null || n.special != null || target == n) continue;
            Path src = n.path;
            if (toTrash) {
                if (!inTrash( src )) { trashing.add( src ); any = true; }
                continue;
            }
            if (targetDir.equals( trashFiles )) continue;
            if (targetDir.equals( src.getParent() ) && !d.copy()) {   // sama säiliö: vain uusi paikka
                desk.move( n.id, null, it.x(), it.y() );
                if (!inTrash( src )) positions.put( src, it.x(), it.y() );
                any = true;
                continue;
            }
            if (d.copy()) {
                copies.add( new Object[] { src, targetDir, it.x(), it.y() } );
                any = true;
                continue;
            }
            try {
                boolean fromTrash = inTrash( src );
                Path result = FileOps.move( src, targetDir );
                if (fromTrash) {
                    Files.deleteIfExists( trashInfo.resolve( src.getFileName() + ".trashinfo" ) );
                    touched.add( trashFiles );
                } else {
                    touched.add( src.getParent() );
                }
                positions.put( result, it.x(), it.y() );
                any = true;
            } catch (IOException ex) {
                failure = texts.text( "session.drop_failed", "name", src.getFileName().toString(), "error", String.valueOf( ex.getMessage() ) );
            }
        }
        for (Path p : touched) refreshDir( p );
        if (any) d.accept(); else d.reject();
        if (failure != null) error( failure );
        if (!trashing.isEmpty()) trashAll( trashing );
        if (!copies.isEmpty()) copyJob( copies );
    }

    /** Kopioi taustalla: jokainen {lähde, kohdekansio, x, y}; sijainti (x, y) tallennetaan, jos annettu (x &gt;= 0). */
    private void copyJob(List<Object[]> copies) {
        async( failures -> {
            Set<Path> touched = new HashSet<>();
            for (Object[] c : copies) {
                Path src = (Path) c[0], dir = (Path) c[1];
                try {
                    Path result = FileOps.copy( src, dir );
                    if ((int) c[2] >= 0) positions.put( result, (int) c[2], (int) c[3] );
                    touched.add( dir );
                } catch (IOException ex) {
                    failures.add( texts.text( "session.drop_failed", "name", src.getFileName().toString(), "error", String.valueOf( ex.getMessage() ) ) );
                }
            }
            return touched;
        } );
    }

    private synchronized void filesDropped(String id, List<String> files) {
        Node n = byId.get( id );
        if (n == null) return;
        if ("trash".equals( n.special )) {
            trashAll( absoluteExisting( files, null ) );
        } else if (n.dir) {
            copyInto( n.path, files );
        } else if (n.app != null) {
            String err = AppEntries.launch( n.app, files, SessionModule.launchEnv( env ) );
            if (err != null) error( texts.text( "session.open_failed", "name", n.app.name(), "error", err ) );
        }
    }

    private synchronized void backgroundFilesDropped(String containerId, List<String> files) {
        Path dir = pathOfContainer( containerId );
        if (dir != null && !dir.equals( trashFiles )) copyInto( dir, files );
    }

    private static List<Path> absoluteExisting(List<String> files, Path skipParent) {
        List<Path> out = new ArrayList<>();
        for (String f : files) {
            Path src = Path.of( f );
            if (src.isAbsolute() && Files.exists( src ) && !src.getParent().equals( skipParent )) out.add( src );
        }
        return out;
    }

    /** Kopioi ulkoa pudotetut tiedostot kansioon taustalla (jo samassa kansiossa olevaa ei kopioida). */
    private void copyInto(Path dir, List<String> files) {
        List<Object[]> copies = new ArrayList<>();
        for (Path src : absoluteExisting( files, dir )) copies.add( new Object[] { src, dir, -1, -1 } );
        if (!copies.isEmpty()) copyJob( copies );
    }

    private synchronized void create(DesktopApi.CreateRequest r) {
        Path dir = pathOfContainer( r.parentId() );
        if (dir == null || dir.equals( trashFiles )) return;
        try {
            Path p = switch (r.type()) {
                case T_FOLDER -> FileOps.createFolder( dir, r.name() );
                case T_FILE -> FileOps.createFile( dir, r.name() );
                default -> throw new IOException( texts.text( "session.cannot_create" ) );
            };
            positions.put( p, r.x(), r.y() );
            sync( dir );
        } catch (IOException ex) {
            error( texts.text( "session.create_failed", "error", String.valueOf( ex.getMessage() ) ) );
        }
    }

    // --- leikepöytä ---

    private synchronized void clipboard(DesktopApi.ClipboardRequest r) {
        if (r.op().equals( "paste" )) {
            Path dir = pathOfContainer( r.containerId() );
            if (dir != null && !dir.equals( trashFiles )) paste( dir );
            return;
        }
        List<String> files = new ArrayList<>();
        for (String id : r.items()) {
            Node n = byId.get( id );
            if (n != null && n.special == null) files.add( n.path.toString() );
        }
        if (!files.isEmpty()) desk.setClipboard( files, r.op().equals( "cut" ) );
    }

    private void paste(Path dir) {
        desk.getClipboard( cb -> {
            if (cb.files().isEmpty()) return;
            async( failures -> {
                Set<Path> touched = new HashSet<>();
                touched.add( dir );
                for (String f : cb.files()) {
                    Path src = Path.of( f );
                    if (!Files.exists( src )) continue;
                    try {
                        if (cb.cut()) {
                            if (src.getParent().equals( dir )) continue;
                            FileOps.move( src, dir );
                            touched.add( src.getParent() );
                        } else {
                            FileOps.copy( src, dir );
                        }
                    } catch (IOException ex) {
                        failures.add( texts.text( "session.drop_failed", "name", src.getFileName().toString(), "error", String.valueOf( ex.getMessage() ) ) );
                    }
                }
                return touched;
            } );
        } );
    }

    // --- valikkokohdat ---

    private synchronized void itemMenu(String itemId, String id) {
        Node n = byId.get( itemId );
        if (n == null) return;
        switch (id) {
            case "props" -> properties( n );
            case "openwith" -> openWith( n );
            case "inmanager" -> {
                String err = FileOps.openFolder( n.path, SessionModule.launchEnv( env ) );
                if (err != null) error( texts.text( "session.open_failed", "name", n.path.getFileName().toString(), "error", err ) );
            }
            case "terminal" -> terminal( n.path );
            case "wallpaper" -> services.setWallpaper( n.path );
            case "emptytrash" -> emptyTrash();
            case "restore" -> {
                List<Node> list = new ArrayList<>();
                list.add( n );
                restore( list );
            }
            case "purge" -> purgeAsk( n );
            case "eject" -> eject( n );
            default -> { }
        }
    }

    private void purgeAsk(Node n) {
        List<Path> p = List.of( n.path );
        dialogs.message( texts.text( "session.confirm_title" ), texts.text( "session.purge_confirm", "count", "1" ), "warning", List.of( "yes", "no" ), r -> {
            if (r.equals( "yes" )) synchronized (this) { purge( p ); }
        } );
    }

    private void terminal(Path dir) {
        String err = AppEntries.openTerminal( dir, SessionModule.launchEnv( env ) );
        if (err != null) error( err );
    }

    private void properties(Node n) {
        List<String> lines = new ArrayList<>();
        Path p = n.path;
        lines.add( texts.text( "session.prop.name" ) + " " + ( n.app != null ? n.app.name() : p.getFileName().toString() ) );
        lines.add( texts.text( "session.prop.location" ) + " " + ( inTrash( p ) ? String.valueOf( originalPath( p ) ) : String.valueOf( p.getParent() ) ) );
        String type = n.special != null ? texts.text( "session.type." + typeOf( n ) ) : n.dir ? texts.text( "session.type.kansio" ) : n.app != null ? texts.text( "session.type.sovellus" ) : null;
        if (type == null) {
            try {
                type = Files.probeContentType( p );
            } catch (IOException ex) {
                type = null;
            }
        }
        lines.add( texts.text( "session.prop.type" ) + " " + ( type == null ? texts.text( "session.type.tiedosto" ) : type ) );
        try {
            if (n.dir) {
                try (DirectoryStream<Path> ds = Files.newDirectoryStream( p )) {
                    int count = 0;
                    for (Path ignored : ds) count++;
                    lines.add( texts.text( "session.prop.items" ) + " " + count );
                }
            } else {
                lines.add( texts.text( "session.size" ) + " " + FileOps.sizeText( Files.size( p ) ) );
            }
            lines.add( texts.text( "session.modified" ) + " " + LocalDateTime.ofInstant( Files.getLastModifiedTime( p ).toInstant(), ZoneId.systemDefault() ).format( DateTimeFormatter.ofPattern( "d.M.yyyy HH:mm" ) ) );
            try {
                lines.add( texts.text( "session.prop.permissions" ) + " " + java.nio.file.attribute.PosixFilePermissions.toString( Files.getPosixFilePermissions( p ) ) );
                lines.add( texts.text( "session.prop.owner" ) + " " + Files.getOwner( p ).getName() );
            } catch (UnsupportedOperationException ex) {
                // ei POSIX-oikeuksia
            }
        } catch (IOException ex) {
            lines.add( String.valueOf( ex.getMessage() ) );
        }
        dialogs.message( texts.text( "session.props" ).replace( "…", "" ), String.join( "\n", lines ), "info", List.of( "ok" ), r -> { } );
    }

    /** "Avaa ohjelmalla…": kysyy ohjelman nimen (asennetuista) tai komennon ja avaa tiedoston sillä. */
    private void openWith(Node n) {
        dialogs.prompt( texts.text( "session.open_with" ).replace( "…", "" ), texts.text( "session.open_with_prompt" ), "", answer -> {
            if (answer == null || answer.isBlank()) return;
            synchronized (this) {
                String a = answer.strip();
                AppEntries.Entry match = null;
                for (AppEntries.Entry e : services.apps()) {
                    String base = e.id().endsWith( ".desktop" ) ? e.id().substring( 0, e.id().length() - 8 ) : e.id();
                    if (e.name().equalsIgnoreCase( a ) || base.equalsIgnoreCase( a )) { match = e; break; }
                }
                if (match == null) {
                    for (AppEntries.Entry e : services.apps()) if (e.name().toLowerCase( locale ).startsWith( a.toLowerCase( locale ) )) { match = e; break; }
                }
                String err;
                if (match != null) {
                    err = AppEntries.launch( match, List.of( n.path.toString() ), SessionModule.launchEnv( env ) );
                } else {
                    List<String> cmd = new ArrayList<>( AppEntries.tokenize( a ) );
                    cmd.add( n.path.toString() );
                    err = cmd.isEmpty() ? null : AppEntries.run( cmd, n.path.getParent().toString(), SessionModule.launchEnv( env ) );
                }
                if (err != null) error( texts.text( "session.open_failed", "name", n.path.getFileName().toString(), "error", err ) );
            }
        } );
    }

    /** Tyhjän kohdan valikon kohdat, jotka kuuluvat tälle luokalle (järjestys, päivitys, liittäminen, piilotetut, pääte, roskakori). */
    synchronized void background(DesktopApi.BackgroundAction a) {
        Path dir = pathOfContainer( a.containerId() );
        if (dir == null) return;
        String id = a.id();
        switch (id) {
            case "refresh" -> refreshDir( dir );
            case "paste" -> { if (!dir.equals( trashFiles )) paste( dir ); }
            case "terminal" -> terminal( dir );
            case "emptytrash" -> emptyTrash();
            case "hidden" -> {
                showHidden = !showHidden;
                settings.setFlag( "desktop.hidden", showHidden );
                for (String t : List.of( T_FOLDER, T_VOLUME, T_MONITOR )) define( t );
                sendDesktopMenu();
                for (Path f : new ArrayList<>( filled )) refreshDir( f );
            }
            default -> {
                if (id.startsWith( "primary:" )) {   // päänäytön valinta: muistetaan ja pyydetään isännältä
                    String name = id.substring( 8 );
                    settings.set( "primary.monitor", name );
                    desk.setPrimaryMonitor( name );
                    return;
                }
                if (!id.startsWith( "arrange:" )) return;
                String how = id.substring( 8 );
                List<Node> children = new ArrayList<>();
                for (Node n : byPath.values()) if (n.special == null && dir.equals( n.path.getParent() )) children.add( n );
                if (dir.equals( desktopDir )) children.add( trashNode );
                Comparator<Node> byName = Comparator.comparing( n -> n.path.getFileName().toString(), collator );
                if (how.equals( "type" )) children.sort( Comparator.<Node, String>comparing( this::typeOf, collator ).thenComparing( byName ) );
                else children.sort( byName );
                for (Node n : children) positions.remove( n.path );
                List<String> order = new ArrayList<>();
                for (Node n : children) order.add( n.id );
                desk.arrange( a.containerId().equals( DesktopApi.DESKTOP ) ? null : a.containerId(), order, true );
            }
        }
    }

    private Path pathOfContainer(String id) {
        if (id == null || id.equals( DesktopApi.DESKTOP )) return desktopDir;
        Node n = byId.get( id );
        return n != null && n.dir ? n.path : null;
    }

    private synchronized void error(String text) {
        dialogs.message( texts.text( "session.error_title" ), text, "error", List.of( "ok" ), r -> { } );
    }

    // --- ikonien paikat ---

    /** Ikonien paikat tiedostossa: avain on polku, arvo {@code x,y}. */
    static final class Positions {
        private final Path file;
        private final Properties props = new Properties();

        Positions(Path file) {
            this.file = file;
            if (file != null && Files.isRegularFile( file )) {
                try (Reader r = Files.newBufferedReader( file, StandardCharsets.UTF_8 )) {
                    props.load( r );
                } catch (IOException | IllegalArgumentException ex) {
                    System.err.println( "Ikonien paikkoja ei voitu lukea: " + ex.getMessage() );
                }
            }
        }

        synchronized int[] get(Path p) {
            String v = props.getProperty( p.toString() );
            if (v == null) return null;
            try {
                String[] xy = v.split( "," );
                return new int[] { Integer.parseInt( xy[0].trim() ), Integer.parseInt( xy[1].trim() ) };
            } catch (RuntimeException ex) {
                return null;
            }
        }

        synchronized void put(Path p, int x, int y) {
            props.setProperty( p.toString(), x + "," + y );
            save();
        }

        synchronized void remove(Path p) {
            if (props.remove( p.toString() ) != null) save();
        }

        synchronized void moveTree(Path from, Path to) {
            boolean changed = false;
            for (String k : new ArrayList<>( props.stringPropertyNames() )) {
                Path kp = Path.of( k );
                if (!kp.startsWith( from )) continue;
                props.setProperty( to.resolve( from.relativize( kp ).toString() ).toString(), props.getProperty( k ) );
                props.remove( k );
                changed = true;
            }
            if (changed) save();
        }

        private void save() {
            if (file == null) return;
            try {
                if (file.getParent() != null) Files.createDirectories( file.getParent() );
                try (Writer w = Files.newBufferedWriter( file, StandardCharsets.UTF_8 )) {
                    props.store( w, "PKDesktop: ikonien paikat" );
                }
            } catch (IOException ex) {
                System.err.println( "Ikonien paikkoja ei voitu tallentaa: " + ex.getMessage() );
            }
        }
    }
}
