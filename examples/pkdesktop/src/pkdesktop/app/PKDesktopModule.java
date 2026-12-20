package pkdesktop.app;

import java.awt.Point;
import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;
import java.util.function.Function;
import pkdesktop.Actions;
import pkdesktop.DesktopContainer;
import pkdesktop.DesktopItem;
import pkdesktop.DesktopStorage;
import pkdesktop.ItemType;
import pkdesktop.Renaming;
import pkdesktop.TypeLoader;
import pkdesktop.UserStore;
import qonduit.client.DesktopApi;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Menu;
import qonduit.client.Ui;

/**
 * PKDesktop on top of the host: the spec engine (spec/types.xml, summaries, drop prompts, saving)
 * as a Java module, while the host draws the icons and windows and handles dragging.
 * Login: the host draws the login screen, the module checks the credentials ({@link UserStore}) and loads the user's
 * own desktop; logging out saves and empties it.
 * Starting (while the host is running):
 * {@code java -cp dist/PKDesktop.jar pkdesktop.app.PKDesktopModule [--users-dir folder | --file file.xml]}
 * ({@code --file} skips the login and uses one desktop file.)
 *
 * @author petri
 */
public final class PKDesktopModule {

    private final HostClient host;
    private final DesktopApi desk;
    private final UserStore users;       // null = single-file mode without login
    private final Path legacyFile;       // the shared file used before users (migration)
    private DesktopContainer root;       // null = no logged-in user
    private Path file;

    // The host's identifiers (an object has no identifier of its own in the model) and parents
    private final Map<DesktopItem, String> ids = new IdentityHashMap<>();
    private final Map<String, DesktopItem> byId = new HashMap<>();
    private final Map<DesktopItem, DesktopContainer> parents = new IdentityHashMap<>();
    private final Set<String> definedTypes = new HashSet<>();
    private final Set<String> sentIcons = new HashSet<>();
    private Dialogs dialogs;   // QML-valinta- ja kysymysikkunat (spec/qml/dialog.qml)
    private final ItemIcons itemIcons;                                   // the objects' own icons (types.xml icon-field)
    private final Map<DesktopItem, String> iconOf = new IdentityHashMap<>();   // the object's icon sent to the host
    private final Map<String, FormUi> forms = new HashMap<>();   // the open field forms (object identifier -> form)
    private ScreenSettings screenTexts;
    private LoginUi loginUi;      // null = no login
    private MenuSettings menus;      // spec/menus.xml, null if missing
    private String sessionUser;      // null = no logged-in user
    private int counter = 1;
    private final ShellSettings settings;   // zoom and notification area settings (settings.properties)

    private PKDesktopModule(HostClient host, UserStore users, Path legacyFile, Path settingsFile) {
        this.host = host;
        this.settings = new ShellSettings( settingsFile );
        this.desk = host.desktop();
        this.itemIcons = new ItemIcons( desk );
        this.users = users;
        this.legacyFile = legacyFile;
    }

    public static void main(String[] args) throws Exception {
        run( args );
    }

    /**
     * Runs the module: connects to the host, shows the login and handles the events until the host closes.
     * Options: {@code --users-dir folder} (user data), {@code --file file.xml} (no login).
     */
    public static void run(String[] args) throws Exception {
        Path single = null;
        Path usersDir = UserStore.defaultBase();
        for (int i = 0; i + 1 < args.length; i++) {
            if (args[i].equals( "--file" )) single = Path.of( args[i + 1] );
            if (args[i].equals( "--users-dir" )) usersDir = Path.of( args[i + 1] );
        }
        TypeLoader.load();

        try (HostClient host = HostClient.connectWithRetry( "PKDesktop", 10_000 )) {
            Path settingsDir = single != null && single.toAbsolutePath().getParent() != null ? single.toAbsolutePath().getParent() : usersDir.resolve( "host" );
            PKDesktopModule app = new PKDesktopModule( host, single == null ? new UserStore( usersDir ) : null,
                    usersDir.resolve( "host" ).resolve( "desktop.xml" ), settingsDir.resolve( "settings.properties" ) );
            app.start( single );
            try {
                host.run();
            } finally {
                app.save();
            }
        }
    }

    // --- startup ---

    private void start(Path singleFile) {
        screenTexts = ScreenSettings.load();   // the texts of the login, the form and the windows (spec/screens.xml)
        dialogs = new Dialogs( host, screenTexts );
        UiSettings.apply( host );   // the host's theme and texts from the spec/theme.xml and strings.xml files
        WmSettings.apply( host );   // the rules for other programs' windows from the spec/windows.xml file
        ShellUi.apply( host, screenTexts, settings );   // the QML of the taskbar, the menus, the frames and the pane
        if (settings.zoom() != 1) setZoom( settings.zoom(), false );   // the saved icon size
        WmPolicy.start( host );     // shortcuts, workspaces and layouts from the spec/keys.xml file
        menus = MenuSettings.load();
        refreshMenus();
        host.ui().onMenuAction( this::handleMenuAction );
        for (ItemType t : ItemType.all()) defineType( t );
        desk.onOpen( this::handleOpen );
        desk.onDrop( this::handleDrop );
        desk.onDeleteRequests( this::handleDelete );
        desk.onRenameRequest( this::handleRename );
        desk.onFilesDropped( this::handleFilesDropped );
        desk.onCreateRequest( this::handleCreate );
        desk.onBackgroundMenu( this::handleBackground );   // arrange and zoom (the empty-spot menu of the desktop and containers)
        desk.onIconZoom( d -> zoom( d > 0 ? 1 : -1 ) );

        if (singleFile != null) {   // no login: one desktop file
            openSession( singleFile, null );
            return;
        }
        loginUi = new LoginUi( host, screenTexts );
        showLogin();
    }

    // --- login and session ---

    private void showLogin() {
        loginUi.show( users.isEmpty(), users.getLastUser(), this::handleLogin );
    }

    // The login screen is this module's own full-screen view; the credentials are checked here (SPEC.md 5.1).
    // Returns an error message, or null if it succeeded.
    private String handleLogin(boolean create, String username, char[] password, char[] confirm) {
        try {
            String user;
            if (create) {
                user = users.create( username, password );
            } else {
                user = users.verify( username, password );
                if (user == null) return screenTexts.text( "login.bad_credentials" );
                users.setLastUser( user );
            }
            loginUi.welcome( user, null );   // covers the login screen; the desktop loads below it
            openSession( users.desktopFile( user ), user );
            return null;
        } catch (IllegalArgumentException ex) {
            return ex.getMessage();   // e.g. an invalid user name or too short a password
        }
    }

    /** Loads the user's desktop and sends it to the host. */
    private void openSession(Path desktopFile, String user) {
        root = new DesktopContainer( "Desktop", TypeLoader.ROOT );
        file = desktopFile;
        itemIcons.setBase( desktopFile.toAbsolutePath().getParent() );
        sessionUser = user;
        refreshMenus();
        if (!DesktopStorage.load( desktopFile, root )) {
            // A desktop saved before users moves to the only user; otherwise the example desktop
            boolean migrated = users != null && users.names().size() == 1 && DesktopStorage.load( legacyFile, root );
            if (!migrated && !DesktopStorage.loadDemo( root )) System.err.println( "The example desktop could not be loaded" );
        }
        for (DesktopItem item : new ArrayList<>( root.getChildren() )) register( item, root );
        refreshAll();
    }

    /** Logging out: saves, removes the objects and windows from the host and shows the login screen. */
    private void endSession() {
        if (root == null) return;
        save();
        for (FormUi f : new ArrayList<>( forms.values() )) f.close();
        dialogs.closeAll();
        forms.clear();
        for (DesktopItem child : new ArrayList<>( root.getChildren() )) desk.remove( ids.get( child ) );   // with the subtree
        ids.clear();
        byId.clear();
        parents.clear();
        root = null;
        file = null;
        sessionUser = null;
        refreshMenus();
        if (users != null) showLogin();
    }

    private void defineType(ItemType t) {
        if (!definedTypes.add( t.getId() )) return;
        sendIcon( t.getIconFile() );
        DesktopApi.TypeBuilder b = desk.type( t.getId() ).label( t.getId() ).creatable();
        if (!t.getIconFile().isEmpty()) b.icon( t.getIconFile() );
        if (t.getMenu() != null) b.menu( MenuSettings.typeMenu( t.getMenu() ) );
        if (!t.getIconField().isEmpty()) b.acceptsFiles();   // an image can be dropped on the icon from a file manager (SPEC.md 4.6)
        if (t.isContainer()) {
            b.container();
            List<Map<String, Object>> bg = new ArrayList<>( MenuSettings.typeMenu( t.getBackgroundMenu() ) );   // the own menu + the shared arrange choices
            if (!bg.isEmpty()) bg.add( Menu.separator() );
            bg.add( Menu.item( "arrange:name", screenTexts.text( "arrange.name" ) ) );
            bg.add( Menu.item( "arrange:type", screenTexts.text( "arrange.type" ) ) );
            bg.add( Menu.item( "arrange:auto", screenTexts.text( "arrange.auto" ) ) );
            b.backgroundMenu( bg );
            if (!t.getAccepted().isEmpty()) b.accepts( t.getAccepted().stream().map( ItemType::getId ).toArray( String[]::new ) );
        }
        b.define();
    }

    /** Sends the type's icon from the spec/icons folder to the host (protocol 7.10), so the host does not need to find it itself. */
    private void sendIcon(String file) {
        if (file.isEmpty() || !sentIcons.add( file )) return;
        try (java.io.InputStream in = pkdesktop.SpecFiles.open( "icons/" + file )) {
            desk.defineIcon( file, in.readAllBytes() );
        } catch (IOException ex) {
            System.err.println( "The icon could not be read (spec/icons/" + file + "): " + ex.getMessage() );   // the host tries its own file
        }
    }

    // --- arranging and the icon size ---

    private static final double[] ZOOM_LEVELS = {0.75, 1.0, 1.25, 1.5, 2.0};
    private int zoomIndex = 1;

    private void handleBackground(DesktopApi.BackgroundAction a) {
        String id = a.id();
        if (id.startsWith( "arrange:" )) {
            DesktopContainer c = root == null ? null : containerOf( a.containerId() );
            if (c != null) arrange( c, id.substring( 8 ) );
        } else if (id.startsWith( "zoom:" )) {
            switch (id.substring( 5 )) {
                case "in" -> zoom( 1 );
                case "out" -> zoom( -1 );
                default -> setZoom( 1, true );
            }
        }
    }

    /** Arranges the container's objects ({@code name}, {@code type}) or only removes the fixed positions ({@code auto}); the result is saved. */
    private void arrange(DesktopContainer c, String how) {
        java.text.Collator collator = java.text.Collator.getInstance( java.util.Locale.ENGLISH );
        java.util.Comparator<DesktopItem> byName = (x, y) -> collator.compare( x.getName(), y.getName() );
        switch (how) {
            case "name" -> c.sortChildren( byName );
            case "type" -> c.sortChildren( java.util.Comparator.<DesktopItem, String>comparing( i -> i.getType().getId(), collator ).thenComparing( byName ) );
            default -> { }
        }
        for (DesktopItem child : c.getChildren()) child.setLocation( null );
        List<String> order = new ArrayList<>();
        for (DesktopItem child : c.getChildren()) if (ids.containsKey( child )) order.add( ids.get( child ) );
        desk.arrange( idOf( c ), order, true );
        save();
    }

    private void zoom(int direction) { setZoom( zoomIndex + direction, true ); }

    /** The icon size is theme: the module scales the theme's icon dimensions and sends them to the host. */
    private void setZoom(int index, boolean persist) {
        zoomIndex = Math.max( 0, Math.min( ZOOM_LEVELS.length - 1, index ) );
        if (persist) settings.setZoom( zoomIndex );
        double f = ZOOM_LEVELS[zoomIndex];
        Map<String, Object> metrics = new java.util.LinkedHashMap<>();
        metrics.put( "icon_size", (int) Math.round( QmlTheme.metric( "icon_size", 48 ) * f ) );
        metrics.put( "icon_width", (int) Math.round( QmlTheme.metric( "icon_width", 92 ) * f ) );
        metrics.put( "icon_height", (int) Math.round( QmlTheme.metric( "icon_height", 98 ) * f ) );
        host.ui().setTheme( Map.of( "metrics", metrics ) );
    }

    // --- valikot (spec/menus.xml) ---

    /** Sends the Start menu and the desktop menu according to the current session. */
    private void refreshMenus() {
        if (menus == null) return;
        host.ui().setStartMenu( menus.startMenu( sessionUser ) );
        desk.setDesktopMenu( menus.desktopMenu( sessionUser ) );
    }

    private void handleMenuAction(String id) {
        if (id.equals( "logout" )) {
            endSession();
        } else if (id.startsWith( "launch:" ) && menus != null) {
            try {
                menus.launchers().get( Integer.parseInt( id.substring( 7 ) ) ).start();
            } catch (IOException | RuntimeException ex) {
                System.err.println( "Starting the module failed: " + ex );
            }
        }
    }

    // --- syncing the model and the host ---

    /** Registers the object (and its contents) with the host. */
    private void register(DesktopItem item, DesktopContainer parent) {
        defineType( item.getType() );   // an unknown type of a saved desktop is defined on the fly
        String id = "i" + counter++;
        ids.put( item, id );
        byId.put( id, item );
        parents.put( item, parent );
        Point loc = item.getLocation();
        String icon = itemIcons.nameFor( item );
        iconOf.put( item, icon );
        desk.add( id, idOf( parent ), item.getType().getId(), item.getName(), loc == null ? null : loc.x, loc == null ? null : loc.y,
                icon.isEmpty() ? null : icon );
        if (item instanceof DesktopContainer c) {
            for (DesktopItem child : new ArrayList<>( c.getChildren() )) register( child, c );
        }
    }

    private void unregister(DesktopItem item) {
        if (item instanceof DesktopContainer c) for (DesktopItem child : new ArrayList<>( c.getChildren() )) unregister( child );
        byId.remove( ids.remove( item ) );
        iconOf.remove( item );
        parents.remove( item );
    }

    private String idOf(DesktopContainer c) { return c == root ? DesktopApi.DESKTOP : ids.get( c ); }

    private DesktopContainer containerOf(String id) {
        if (DesktopApi.DESKTOP.equals( id )) return root;   // null if not logged in
        return byId.get( id ) instanceof DesktopContainer c ? c : null;
    }

    private void refreshAll() {
        for (DesktopItem item : new ArrayList<>( byId.values() )) if (item instanceof DesktopContainer c) refreshStatus( c );
    }

    /** The container's status line from types.xml's summary. */
    private void refreshStatus(DesktopContainer c) {
        if (c == root || !ids.containsKey( c )) return;
        Function<DesktopContainer, String> summary = c.getType().getSummary();
        if (summary != null) desk.status( ids.get( c ), summary.apply( c ) );
    }

    void save() {
        if (root == null || file == null) return;
        try {
            DesktopStorage.save( root, file );
        } catch (Exception ex) {
            System.err.println( "Saving failed: " + ex );
        }
    }

    /** A change of the icon field updates the object's own icon (SPEC.md 4.6); an empty or invalid image restores the type's icon. */
    private void refreshIcon(DesktopItem item) {
        String id = ids.get( item );
        if (id == null || item.getType().getIconField().isEmpty()) return;
        String icon = itemIcons.nameFor( item );
        if (icon.equals( iconOf.getOrDefault( item, "" ) )) return;
        iconOf.put( item, icon );
        desk.setIcon( id, icon );
    }

    // --- dropping (SPEC.md 2.3) ---

    private boolean canDrop(DesktopItem item, DesktopContainer target) {
        if (!target.accepts( item )) return false;
        return !(item instanceof DesktopContainer c && (c == target || c.containsDeep( target )));   // no cycle
    }

    // A drop can concern several selected objects (drop.items()): the whole drop is accepted or rejected at once
    private void handleDrop(DesktopApi.Drop drop) {
        DesktopContainer target = root == null ? null : containerOf( drop.targetId() );
        List<DesktopItem> items = new ArrayList<>();
        for (DesktopApi.DropItem di : drop.items()) {
            DesktopItem item = byId.get( di.itemId() );
            if (item == null || target == null || !canDrop( item, target ) || items.contains( item )) {
                drop.reject();
                return;
            }
            items.add( item );
        }
        if (items.isEmpty()) {
            drop.reject();
            return;
        }
        boolean copy = drop.copy();
        List<DesktopContainer> oldParents = new ArrayList<>();
        // The copies are created before asking, so the answers go to the copies and not to the originals
        List<DesktopItem> toAdd = new ArrayList<>();
        for (DesktopItem item : items) {
            oldParents.add( parents.get( item ) );
            toAdd.add( copy ? item.copy() : item );
        }
        Runnable apply = () -> {
            if (containerOf( drop.targetId() ) != target) {
                drop.reject();   // the target went away during the prompts
                return;
            }
            for (DesktopItem item : items) {
                if (!ids.containsKey( item )) {   // the object went away
                    drop.reject();
                    return;
                }
            }
            for (int i = 0; i < items.size(); i++) {
                DesktopApi.DropItem di = drop.items().get( i );
                applyDrop( new Point( di.x(), di.y() ), items.get( i ), toAdd.get( i ), oldParents.get( i ), target );
            }
            drop.accept();   // the state changes were sent before the answer (protocol 7.4)
            refreshStatus( target );
            for (DesktopContainer p : new java.util.LinkedHashSet<>( oldParents )) if (p != target) refreshStatus( p );
            save();
        };
        // The drop prompts are asked for each object in turn; cancelling rejects the whole drop
        List<Integer> needAsk = new ArrayList<>();
        for (int i = 0; i < items.size(); i++) {
            if ((target != oldParents.get( i ) || copy) && !target.getType().getDropAsks().isEmpty()) needAsk.add( i );
        }
        askNext( target, toAdd, needAsk, 0, ok -> { if (ok) apply.run(); else drop.reject(); } );
    }

    private void askNext(DesktopContainer target, List<DesktopItem> toAdd, List<Integer> needAsk, int at, Consumer<Boolean> done) {
        if (at >= needAsk.size()) {
            done.accept( true );
            return;
        }
        DropRunner.run( dialogs, target, toAdd.get( needAsk.get( at ) ), target.getType().getDropAsks(),
                ok -> { if (ok) askNext( target, toAdd, needAsk, at + 1, done ); else done.accept( false ); } );
    }

    // One object's state change (a move or a Ctrl copy); the acceptance and the updates are done after the whole drop
    private void applyDrop(Point loc, DesktopItem item, DesktopItem toAdd, DesktopContainer oldParent, DesktopContainer target) {
        if (toAdd != item) {   // Ctrl copy: a new deep copy, the original stays
            toAdd.setLocation( loc );
            target.addChild( toAdd );
            register( toAdd, target );
        } else if (oldParent == target) {   // only the position changes
            item.setLocation( loc );
            desk.move( ids.get( item ), null, loc.x, loc.y );
        } else {
            oldParent.removeChild( item );
            target.addChild( item );
            parents.put( item, target );
            item.setLocation( loc );
            desk.move( ids.get( item ), idOf( target ), loc.x, loc.y );
        }
    }

    // --- deletion and creation ---

    // Deleting several selected objects: one confirmation for the whole set
    private void handleDelete(List<String> idList) {
        List<DesktopItem> items = new ArrayList<>();
        for (String id : idList) {
            DesktopItem item = byId.get( id );
            if (item != null && !items.contains( item )) items.add( item );
        }
        if (items.isEmpty()) return;
        String question = items.size() == 1 ? screenTexts.text( "dialog.delete_one", "name", items.get( 0 ).getName() )
                : screenTexts.text( "dialog.delete_many", "count", String.valueOf( items.size() ) );
        dialogs.message( screenTexts.text( "dialog.delete_title" ), question, "question", List.of( "yes", "no" ), button -> {
            if (!button.equals( "yes" )) return;
            Set<DesktopContainer> touched = new java.util.LinkedHashSet<>();
            for (DesktopItem item : items) {
                DesktopContainer parent = parents.get( item );
                if (parent == null || !ids.containsKey( item )) continue;   // already gone (e.g. the contents of a deleted container)
                String itemId = ids.get( item );
                parent.removeChild( item );
                unregister( item );
                desk.remove( itemId );
                touched.add( parent );
            }
            for (DesktopContainer p : touched) refreshStatus( p );
            save();
        } );
    }

    // Renaming an object (SPEC.md 2.5.1): an invalid name is skipped; an accepted one is saved and told to the host
    private void handleRename(String id, String requested) {
        DesktopItem item = byId.get( id );
        String name = Renaming.itemName( requested );
        if (item == null || name == null || name.equals( item.getName() )) return;
        item.setName( name );
        desk.rename( id, name );
        FormUi form = forms.get( id );
        if (form != null) form.renamed();
        save();
    }

    // File(s) were dropped on an icon from a file manager: the first valid image is copied to the desktop's folder and
    // set in the object's icon field (SPEC.md 4.6); updating the icon and saving happen as in a field change
    private void handleFilesDropped(String id, List<String> files) {
        DesktopItem item = byId.get( id );
        String field = item == null ? "" : item.getType().getIconField();
        if (field.isEmpty() || files.isEmpty()) return;
        String problem = null;
        for (String f : files) {
            Path p = Path.of( f );
            problem = ItemIcons.validate( p );
            if (problem != null) continue;
            String rel = itemIcons.importImage( p );
            if (rel == null) {
                problem = "the image could not be copied to the desktop's folder";
                continue;
            }
            item.getProperties().put( field, rel );
            afterEdit( item );
            FormUi form = forms.get( id );
            if (form != null) form.refresh();   // an open form shows the new value and the preview
            return;
        }
        dialogs.message( screenTexts.text( "dialog.image_title" ), screenTexts.text( "dialog.image_error", "file", Path.of( files.get( 0 ) ).getFileName().toString(), "reason", String.valueOf( problem ) ),
                "warning", List.of( "ok" ), b -> { } );
    }

    private void handleCreate(DesktopApi.CreateRequest req) {
        if (root == null) return;
        ItemType type = ItemType.byId( req.type() );
        DesktopContainer parent = containerOf( req.parentId() );
        if (type == null || parent == null || !parent.acceptsType( type )) return;
        DesktopItem item = type.create( req.name() );
        item.setLocation( new Point( req.x(), req.y() ) );
        Runnable add = () -> {
            if (containerOf( req.parentId() ) != parent) return;   // the parent went away
            parent.addChild( item );
            register( item, parent );
            refreshStatus( parent );
            save();
        };
        // Creation runs the drop hook like a drop (cancelling = not created)
        if (!parent.getType().getDropAsks().isEmpty()) {
            DropRunner.run( dialogs, parent, item, parent.getType().getDropAsks(), ok -> { if (ok) add.run(); } );
        } else {
            add.run();
        }
    }

    // --- opening ---

    private void handleOpen(String id) {
        DesktopItem item = byId.get( id );
        if (item == null) return;
        if ("count-report".equals( item.getType().getActionKind() )) {
            dialogs.message( screenTexts.text( "dialog.report_title" ), Actions.reportText( root ), "info", List.of( "ok" ), b -> { } );
        } else {
            openForm( item );
        }
    }

    private void openForm(DesktopItem item) {
        String id = ids.get( item );
        if (forms.containsKey( id )) return;   // the same form does not open twice
        FormUi form = new FormUi( host, screenTexts, itemIcons, id, item, this::afterEdit, () -> forms.remove( id ) );
        forms.put( id, form );
        form.open();
    }

    private void afterEdit(DesktopItem item) {
        refreshIcon( item );
        DesktopContainer parent = parents.get( item );
        if (parent != null) refreshStatus( parent );
        save();
    }
}
