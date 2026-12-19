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
 * PKDesktop isännän päällä: speksimoottori (spec/types.xml, yhteenvedot, pudotuskysymykset, tallennus)
 * Java-moduulina, kun isäntä piirtää ikonit, ikkunat ja hoitaa raahauksen.
 * Kirjautuminen: isäntä piirtää kirjautumisruudun, moduuli tarkistaa tunnukset ({@link UserStore}) ja lataa käyttäjän
 * oman työpöydän; uloskirjautuminen tallentaa ja tyhjentää sen.
 * Käynnistys (isännän ollessa käynnissä):
 * {@code java -cp dist/PKDesktop.jar pkdesktop.app.PKDesktopModule [--users-dir kansio | --file tiedosto.xml]}
 * ({@code --file} ohittaa kirjautumisen ja käyttää yhtä työpöytätiedostoa.)
 *
 * @author petri
 */
public final class PKDesktopModule {

    private final HostClient host;
    private final DesktopApi desk;
    private final UserStore users;       // null = yhden tiedoston tila ilman kirjautumista
    private final Path legacyFile;       // ennen käyttäjiä käytetty yhteinen tiedosto (siirtymä)
    private DesktopContainer root;       // null = ei kirjautunutta käyttäjää
    private Path file;

    // Isännän tunnisteet (oliolla ei ole omaa tunnistetta mallissa) ja vanhemmat
    private final Map<DesktopItem, String> ids = new IdentityHashMap<>();
    private final Map<String, DesktopItem> byId = new HashMap<>();
    private final Map<DesktopItem, DesktopContainer> parents = new IdentityHashMap<>();
    private final Set<String> definedTypes = new HashSet<>();
    private final Set<String> sentIcons = new HashSet<>();
    private Dialogs dialogs;   // QML-valinta- ja kysymysikkunat (spec/qml/dialog.qml)
    private final ItemIcons itemIcons;                                   // olioiden omat kuvakkeet (types.xml icon-field)
    private final Map<DesktopItem, String> iconOf = new IdentityHashMap<>();   // isännälle lähetetty olion kuvake
    private final Map<String, FormUi> forms = new HashMap<>();   // avoimet kenttälomakkeet (olion tunniste -> lomake)
    private ScreenSettings screenTexts;
    private LoginUi loginUi;      // null = ei kirjautumista
    private MenuSettings menus;      // spec/menus.xml, null jos puuttuu
    private String sessionUser;      // null = ei kirjautunutta käyttäjää
    private int counter = 1;
    private final ShellSettings settings;   // zoom ja ilmoitusalueen asetukset (settings.properties)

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
     * Suorittaa moduulin: yhdistää isäntään, näyttää kirjautumisen ja käsittelee tapahtumat, kunnes isäntä sulkeutuu.
     * Valinnat: {@code --users-dir kansio} (käyttäjätiedot), {@code --file tiedosto.xml} (ei kirjautumista).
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

    // --- käynnistys ---

    private void start(Path singleFile) {
        screenTexts = ScreenSettings.load();   // kirjautumisen, lomakkeen ja ikkunoiden tekstit (spec/screens.xml)
        dialogs = new Dialogs( host, screenTexts );
        UiSettings.apply( host );   // isännän teema ja tekstit spec/theme.xml- ja strings.xml-tiedostoista
        WmSettings.apply( host );   // muiden ohjelmien ikkunoiden säännöt spec/windows.xml-tiedostosta
        ShellUi.apply( host, screenTexts, settings );   // tehtäväpalkin, valikoiden, kehysten ja paneelin QML
        if (settings.zoom() != 1) setZoom( settings.zoom(), false );   // tallennettu ikonikoko
        WmPolicy.start( host );     // pikanäppäimet, työtilat ja asettelut spec/keys.xml-tiedostosta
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
        desk.onBackgroundMenu( this::handleBackground );   // järjestä ja zoomaa (työpöydän ja säiliöiden tyhjän kohdan valikko)
        desk.onIconZoom( d -> zoom( d > 0 ? 1 : -1 ) );

        if (singleFile != null) {   // ei kirjautumista: yksi työpöytätiedosto
            openSession( singleFile, null );
            return;
        }
        loginUi = new LoginUi( host, screenTexts );
        showLogin();
    }

    // --- kirjautuminen ja sessio ---

    private void showLogin() {
        loginUi.show( users.isEmpty(), users.getLastUser(), this::handleLogin );
    }

    // Kirjautumisruutu on tämän moduulin oma täysruudun näkymä; tunnukset tarkistetaan täällä (SPEC.md 5.1).
    // Palauttaa virheilmoituksen tai null, jos onnistui.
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
            loginUi.welcome( user, null );   // peittää kirjautumisruudun; työpöytä latautuu sen alla
            openSession( users.desktopFile( user ), user );
            return null;
        } catch (IllegalArgumentException ex) {
            return ex.getMessage();   // esim. virheellinen tunnus tai liian lyhyt salasana
        }
    }

    /** Lataa käyttäjän työpöydän ja lähettää sen isännälle. */
    private void openSession(Path desktopFile, String user) {
        root = new DesktopContainer( "Työpöytä", TypeLoader.ROOT );
        file = desktopFile;
        itemIcons.setBase( desktopFile.toAbsolutePath().getParent() );
        sessionUser = user;
        refreshMenus();
        if (!DesktopStorage.load( desktopFile, root )) {
            // Ennen käyttäjiä tallennettu työpöytä siirtyy ainoalle käyttäjälle; muuten esimerkkityöpöytä
            boolean migrated = users != null && users.names().size() == 1 && DesktopStorage.load( legacyFile, root );
            if (!migrated && !DesktopStorage.loadDemo( root )) System.err.println( "Esimerkkityöpöytää ei voitu ladata" );
        }
        for (DesktopItem item : new ArrayList<>( root.getChildren() )) register( item, root );
        refreshAll();
    }

    /** Uloskirjautuminen: tallentaa, poistaa oliot ja ikkunat isännältä ja näyttää kirjautumisruudun. */
    private void endSession() {
        if (root == null) return;
        save();
        for (FormUi f : new ArrayList<>( forms.values() )) f.close();
        dialogs.closeAll();
        forms.clear();
        for (DesktopItem child : new ArrayList<>( root.getChildren() )) desk.remove( ids.get( child ) );   // alipuu mukana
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
        if (!t.getIconField().isEmpty()) b.acceptsFiles();   // kuvan voi pudottaa tiedostonhallinnasta ikonille (SPEC.md 4.6)
        if (t.isContainer()) {
            b.container();
            List<Map<String, Object>> bg = new ArrayList<>( MenuSettings.typeMenu( t.getBackgroundMenu() ) );   // oma valikko + yhteiset järjestysvalinnat
            if (!bg.isEmpty()) bg.add( Menu.separator() );
            bg.add( Menu.item( "arrange:name", screenTexts.text( "arrange.name" ) ) );
            bg.add( Menu.item( "arrange:type", screenTexts.text( "arrange.type" ) ) );
            bg.add( Menu.item( "arrange:auto", screenTexts.text( "arrange.auto" ) ) );
            b.backgroundMenu( bg );
            if (!t.getAccepted().isEmpty()) b.accepts( t.getAccepted().stream().map( ItemType::getId ).toArray( String[]::new ) );
        }
        b.define();
    }

    /** Lähettää tyypin kuvakkeen spec/icons-kansiosta isännälle (protokolla 7.10), jotta isännän ei tarvitse löytää sitä itse. */
    private void sendIcon(String file) {
        if (file.isEmpty() || !sentIcons.add( file )) return;
        try (java.io.InputStream in = pkdesktop.SpecFiles.open( "icons/" + file )) {
            desk.defineIcon( file, in.readAllBytes() );
        } catch (IOException ex) {
            System.err.println( "Kuvaketta ei voitu lukea (spec/icons/" + file + "): " + ex.getMessage() );   // isäntä yrittää omaa tiedostoaan
        }
    }

    // --- järjestäminen ja ikonikoko ---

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

    /** Järjestää säiliön oliot ({@code name}, {@code type}) tai vain poistaa kiinteät paikat ({@code auto}); tulos tallennetaan. */
    private void arrange(DesktopContainer c, String how) {
        java.text.Collator collator = java.text.Collator.getInstance( java.util.Locale.forLanguageTag( "fi" ) );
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

    /** Ikonikoko on teemaa: moduuli skaalaa teeman ikonimitat ja lähettää ne isännälle. */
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

    /** Lähettää Käynnistä-valikon ja työpöydän valikon nykyisen istunnon mukaan. */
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
                System.err.println( "Moduulin käynnistys epäonnistui: " + ex );
            }
        }
    }

    // --- mallin ja isännän synkronointi ---

    /** Rekisteröi olion (ja sisällön) isännälle. */
    private void register(DesktopItem item, DesktopContainer parent) {
        defineType( item.getType() );   // tallennetun työpöydän tuntematon tyyppi määritellään lennosta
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
        if (DesktopApi.DESKTOP.equals( id )) return root;   // null, jos ei kirjautunut
        return byId.get( id ) instanceof DesktopContainer c ? c : null;
    }

    private void refreshAll() {
        for (DesktopItem item : new ArrayList<>( byId.values() )) if (item instanceof DesktopContainer c) refreshStatus( c );
    }

    /** Säiliön tilarivi types.xml:n yhteenvedosta. */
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
            System.err.println( "Tallennus epäonnistui: " + ex );
        }
    }

    /** Kuvakekentän muutos päivittää olion oman kuvakkeen (SPEC.md 4.6); tyhjä tai virheellinen kuva palauttaa tyypin kuvakkeen. */
    private void refreshIcon(DesktopItem item) {
        String id = ids.get( item );
        if (id == null || item.getType().getIconField().isEmpty()) return;
        String icon = itemIcons.nameFor( item );
        if (icon.equals( iconOf.getOrDefault( item, "" ) )) return;
        iconOf.put( item, icon );
        desk.setIcon( id, icon );
    }

    // --- pudotus (SPEC.md 2.3) ---

    private boolean canDrop(DesktopItem item, DesktopContainer target) {
        if (!target.accepts( item )) return false;
        return !(item instanceof DesktopContainer c && (c == target || c.containsDeep( target )));   // ei sykliä
    }

    // Pudotus voi koskea useaa valittua olioa (drop.items()): koko pudotus hyväksytään tai hylätään kerralla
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
        // Kopiot luodaan ennen kysymistä, jotta vastaukset menevät kopioille eikä alkuperäisille
        List<DesktopItem> toAdd = new ArrayList<>();
        for (DesktopItem item : items) {
            oldParents.add( parents.get( item ) );
            toAdd.add( copy ? item.copy() : item );
        }
        Runnable apply = () -> {
            if (containerOf( drop.targetId() ) != target) {
                drop.reject();   // kohde ehti poistua kysymysten aikana
                return;
            }
            for (DesktopItem item : items) {
                if (!ids.containsKey( item )) {   // olio ehti poistua
                    drop.reject();
                    return;
                }
            }
            for (int i = 0; i < items.size(); i++) {
                DesktopApi.DropItem di = drop.items().get( i );
                applyDrop( new Point( di.x(), di.y() ), items.get( i ), toAdd.get( i ), oldParents.get( i ), target );
            }
            drop.accept();   // tilanmuutokset lähetettiin ennen vastausta (protokolla 7.4)
            refreshStatus( target );
            for (DesktopContainer p : new java.util.LinkedHashSet<>( oldParents )) if (p != target) refreshStatus( p );
            save();
        };
        // Pudotuskysymykset kysytään jokaiselle oliolle vuorotellen; peruutus hylkää koko pudotuksen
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

    // Yhden olion tilanmuutos (siirto tai Ctrl-kopio); hyväksyntä ja päivitykset tehdään koko pudotuksen jälkeen
    private void applyDrop(Point loc, DesktopItem item, DesktopItem toAdd, DesktopContainer oldParent, DesktopContainer target) {
        if (toAdd != item) {   // Ctrl-kopio: uusi syväkopio, alkuperäinen pysyy
            toAdd.setLocation( loc );
            target.addChild( toAdd );
            register( toAdd, target );
        } else if (oldParent == target) {   // vain paikka muuttuu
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

    // --- poisto ja luonti ---

    // Usean valitun olion poisto: yksi varmistus koko joukolle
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
                if (parent == null || !ids.containsKey( item )) continue;   // jo poistunut (esim. poistetun säiliön sisältö)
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

    // Olion nimen vaihto (SPEC.md 2.5.1): virheellinen nimi ohitetaan; hyväksytty tallennetaan ja kerrotaan isännälle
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

    // Tiedosto(ja) pudotettiin tiedostonhallinnasta ikonille: ensimmäinen kelvollinen kuva kopioidaan työpöydän kansioon ja
    // asetetaan olion kuvakekenttään (SPEC.md 4.6); kuvakkeen päivitys ja tallennus tapahtuvat kuten kentän muutoksessa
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
                problem = "kuvaa ei voitu kopioida työpöydän kansioon";
                continue;
            }
            item.getProperties().put( field, rel );
            afterEdit( item );
            FormUi form = forms.get( id );
            if (form != null) form.refresh();   // avoin lomake näyttää uuden arvon ja esikatselun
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
            if (containerOf( req.parentId() ) != parent) return;   // vanhempi ehti poistua
            parent.addChild( item );
            register( item, parent );
            refreshStatus( parent );
            save();
        };
        // Luonti ajaa pudotuskoukun kuten pudotus (peruminen = ei luoda)
        if (!parent.getType().getDropAsks().isEmpty()) {
            DropRunner.run( dialogs, parent, item, parent.getType().getDropAsks(), ok -> { if (ok) add.run(); } );
        } else {
            add.run();
        }
    }

    // --- avaaminen ---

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
        if (forms.containsKey( id )) return;   // sama lomake ei aukea kahdesti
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
