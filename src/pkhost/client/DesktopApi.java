package pkhost.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiConsumer;
import java.util.function.Consumer;

/**
 * Isännän oliotyöpöytä (spec/host-protocol.md luku 7): ikonit työpöydällä, säiliöt ikkunoina, raahaus ja pudotus.
 * Isäntä piirtää ja siirtelee; <b>moduuli omistaa tiedot</b> ja päättää, mitä pudotukselle tapahtuu.
 *
 * <pre>{@code
 * DesktopApi desk = host.desktop();
 * desk.type("henkilö").icon("user.png").creatable().define();
 * desk.type("ryhmä").icon("group.png").container().accepts("henkilö").define();
 * desk.add("g1", "ryhmä", "users");
 * desk.add("p1", "g1", "henkilö", "Matti", null, null);
 * desk.onDrop(drop -> { desk.move(drop.itemId(), drop.targetId(), drop.x(), drop.y()); drop.accept(); });
 * }</pre>
 *
 * @author petri
 */
public final class DesktopApi {

    /** Juuri: työpöytä itse on säiliö tällä tunnisteella. */
    public static final String DESKTOP = "desktop";

    private final HostClient host;
    private Consumer<String> onOpen = id -> { };
    private java.util.function.IntConsumer onZoom = d -> { };
    private Consumer<Drop> onDrop = Drop::reject;
    private Consumer<String> onDelete = id -> { };
    private Consumer<List<String>> onDeletes;
    private BiConsumer<String, List<String>> onFiles = (id, files) -> { };
    private BiConsumer<String, String> onRename = (id, name) -> { };
    private Consumer<CreateRequest> onCreate = r -> { };
    private BiConsumer<String, String> onItemMenu = (item, id) -> { };
    private Consumer<BackgroundAction> onBackground = a -> { };
    private Consumer<String> onContainerOpen = id -> { };
    private BiConsumer<String, List<String>> onBackgroundFiles = (id, files) -> { };
    private Consumer<ClipboardRequest> onClipboardRequest = r -> { };
    private Consumer<Monitors> onMonitors = m -> { };
    private volatile Monitors monitors = new Monitors( List.of(), "" );
    private final java.util.ArrayDeque<Consumer<Clipboard>> clipboardWaiters = new java.util.ArrayDeque<>();

    DesktopApi(HostClient host) {
        this.host = host;
    }

    /** Tyypin määrittely (ketjutettava); lähetetään kutsulla {@link TypeBuilder#define()}. */
    public final class TypeBuilder {
        private final Map<String, Object> map = new LinkedHashMap<>();

        private TypeBuilder(String id) {
            map.put( "action", "define_type" );
            map.put( "type", id );
        }

        public TypeBuilder label(String label) { map.put( "label", label ); return this; }

        /** Kuvan tiedostonimi isännän {@code spec/icons/}-kansiossa. */
        public TypeBuilder icon(String file) { map.put( "icon", file ); return this; }

        /** Tyyppi on säiliö: avautuu ikkunaksi, jonka sisällä on muita olioita. */
        public TypeBuilder container() { map.put( "container", true ); return this; }

        /** Tyypit, joita säiliö hyväksyy (ei kutsua = kaikki). */
        public TypeBuilder accepts(String... types) { map.put( "accepts", List.of( types ) ); return this; }

        /**
         * Ikonin oikean painikkeen valikko tälle tyypille (korvaa oletuksen Avaa, Poista…). Tunnisteet {@code open} ja
         * {@code delete} suorittaa isäntä (kuten kaksoisklikkaus ja poistopyyntö); muista tulee {@link DesktopApi#onItemMenu}.
         */
        public TypeBuilder menu(List<Map<String, Object>> items) { map.put( "menu", items ); return this; }

        /** Säiliön tyhjän kohdan valikon omat kohdat (luontikohtien jälkeen; ei alivalikkoja). */
        public TypeBuilder backgroundMenu(List<Map<String, Object>> items) { map.put( "background_menu", items ); return this; }

        /** Tyyppi tarjotaan valikossa "Uusi ...". */
        public TypeBuilder creatable() { map.put( "creatable", true ); return this; }

        /** Tämän tyypin ikonille voi pudottaa tiedostoja tiedostonhallinnasta ({@link DesktopApi#onFilesDropped}). */
        public TypeBuilder acceptsFiles() { map.put( "accepts_files", true ); return this; }

        public void define() { host.send( map ); }
    }

    public TypeBuilder type(String id) { return new TypeBuilder( id ); }

    /** Lisää olion työpöydälle automaattiseen paikkaan. */
    public void add(String id, String type, String name) { add( id, DESKTOP, type, name, null, null ); }

    /** Lisää olion säiliöön; {@code x} ja {@code y} voivat olla null (automaattinen paikka). */
    public void add(String id, String parentId, String type, String name, Integer x, Integer y) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        host.send( m );
    }

    /** Lisää olion omalla kuvakkeella ({@link #defineIcon}in nimi; tyhjä tai tuntematon = tyypin kuvake). */
    public void add(String id, String parentId, String type, String name, Integer x, Integer y, String icon) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        if (icon != null) m.put( "icon", icon );
        host.send( m );
    }

    /**
     * Lähettää oman kuvakkeen isännälle (PNG, JPEG, GIF tai BMP, enintään 512 kt ja 1024×1024 px; moduulia kohden enintään
     * 500 kuvaketta). {@code name} (kirjaimet, numerot, piste, alaviiva, viiva; enintään 64 merkkiä) on tunniste, jota tyypin ({@link TypeBuilder#icon}) ja
     * olion ({@link #setIcon}) kuvakkeena käytetään. Saman nimen uudelleen lähettäminen korvaa kuvan ja päivittää ikonit heti;
     * kuvakkeet poistuvat moduulin mukana. Kuvakkeet ovat moduulikohtaisia: toisen moduulin kuvia ei näe.
     */
    public void defineIcon(String name, byte[] image) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "define_icon" );
        m.put( "icon", name );
        m.put( "data", java.util.Base64.getEncoder().encodeToString( image ) );
        host.send( m );
    }

    /** Lukee kuvan tiedostosta ja lähettää sen ({@link #defineIcon(String, byte[])}). */
    public void defineIcon(String name, java.nio.file.Path file) throws java.io.IOException {
        defineIcon( name, java.nio.file.Files.readAllBytes( file ) );
    }

    /** Vaihtaa olion oman kuvakkeen ({@link #defineIcon}in nimi); tyhjä merkkijono palauttaa tyypin kuvakkeen. */
    public void setIcon(String id, String icon) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "icon", icon );
        host.send( m );
    }

    /** Poistaa olion ja sen sisällön. */
    public void remove(String id) { host.send( item( "item_remove", id ) ); }

    /** Siirtää olion toiseen säiliöön ja/tai paikkaan ({@code parentId} null = sama säiliö). */
    public void move(String id, String parentId, Integer x, Integer y) {
        Map<String, Object> m = item( "item_move", id );
        if (parentId != null) m.put( "parent_id", parentId );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        host.send( m );
    }

    /**
     * Järjestää säiliön oman moduulin oliot: annetut tunnukset siirtyvät annettuun järjestykseen (loput jäävät niiden edelle). {@code auto} poistaa kiinteät paikat,
     * jolloin ikonit asettuvat automaattisesti riveihin. {@code parentId} {@code null} = työpöytä.
     */
    public void arrange(String parentId, List<String> ids, boolean auto) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_arrange" );
        if (parentId != null) m.put( "parent_id", parentId );
        m.put( "ids", ids );
        if (auto) m.put( "auto", true );
        host.send( m );
    }

    /** Ikonikoon muutospyyntö (Ctrl+pyörä paneelilla): +1 suurenna, −1 pienennä. Koko on teemaa, joten moduuli päättää (set_theme: icon_size ym.). */
    public void onIconZoom(java.util.function.IntConsumer handler) { this.onZoom = handler; }

    public void rename(String id, String name) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "name", name );
        host.send( m );
    }

    /** Säiliön ikkunan alareunan tilarivi (esim. yhteenveto). */
    public void status(String id, String text) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "status", text );
        host.send( m );
    }

    /** Työpöydän tyhjän kohdan valikon omat kohdat (luontikohtien jälkeen; ei alivalikkoja). Tyhjä lista poistaa ne. */
    public void setDesktopMenu(List<Map<String, Object>> items) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_desktop_menu" );
        m.put( "items", items );
        host.send( m );
    }

    /**
     * Ottaako työpöydän tausta vastaan tiedostoja, jotka käyttäjä pudottaa tiedostonhallinnasta ({@link #onBackgroundFilesDropped}). Säiliöikkunoiden
     * taustalle pudotus toimii, kun säiliön tyyppi on määritelty {@link TypeBuilder#acceptsFiles()}-valinnalla.
     */
    public void acceptFilesOnDesktop(boolean on) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "desktop_options" );
        m.put( "accepts_files", on );
        host.send( m );
    }

    /** Lisää olion kuvakeviitteellä ({@code theme:<nimi>} tai {@code path:/polku}; muuten kuten {@link #add(String, String, String, String, Integer, Integer, String)}) ja vihjetekstillä. */
    public void add(String id, String parentId, String type, String name, Integer x, Integer y, String icon, String tooltip) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        if (icon != null) m.put( "icon", icon );
        if (tooltip != null) m.put( "tooltip", tooltip );
        host.send( m );
    }

    /** Vaihtaa olion vihjetekstin (tyhjä = "tyyppi: nimi"). */
    public void setTooltip(String id, String tooltip) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "tooltip", tooltip );
        host.send( m );
    }

    // --- tapahtumat ---

    /** Käyttäjä avasi säiliön ikkunan (kaksoisklikkaus, Enter, valikko): hyvä hetki täyttää sisältö laiskasti (esim. kansion tiedostot). */
    public void onContainerOpen(Consumer<String> handler) { this.onContainerOpen = handler; }

    /** Tiedostoja pudotettiin säiliön taustalle ({@link #acceptFilesOnDesktop}, tai säiliötyyppi {@link TypeBuilder#acceptsFiles()}): säiliön tunniste ja polut. */
    public void onBackgroundFilesDropped(BiConsumer<String, List<String>> handler) { this.onBackgroundFiles = handler; }

    /**
     * Leikepöydän pikanäppäin ikonipaneelilla (Ctrl+C, Ctrl+X, Ctrl+V): {@code op} on {@code copy} tai {@code cut} ({@code items} = valitut oliot) tai
     * {@code paste} ({@code containerId} = säiliö tai {@link #DESKTOP}). Moduuli asettaa ({@link #setClipboard}) tai hakee ({@link #getClipboard}) tiedostot.
     */
    public void onClipboardRequest(Consumer<ClipboardRequest> handler) { this.onClipboardRequest = handler; }

    /**
     * Näytöt: kättelyn jälkeen ja aina kun näytöt tai päänäyttö muuttuvat. Päänäytöllä ovat tehtäväpalkki ja juurityöpöytä ({@link #DESKTOP});
     * muille näytöille voi antaa oman työpöydän ({@link #setMonitorDesktop}).
     */
    public void onMonitors(Consumer<Monitors> handler) {
        this.onMonitors = handler;
        host.send( new LinkedHashMap<>( Map.of( "action", "subscribe_monitors" ) ) );   // isäntä lähettää tiedot nyt ja jokaisesta muutoksesta
    }

    /** Viimeisin tieto näytöistä (tyhjä, kunnes isäntä on lähettänyt sen). */
    public Monitors monitors() { return monitors; }

    /** Valitsee päänäytön nimellä (tehtäväpalkki ja juurityöpöytä siirtyvät sinne); tyhjä = isännän oletus. */
    public void setPrimaryMonitor(String name) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_primary_monitor" );
        m.put( "name", name == null ? "" : name );
        host.send( m );
    }

    /**
     * Antaa näytölle oman työpöydän: säiliöolion ({@code containerId}, tyypiltään säiliö) sisältö näytetään koko näytön ikonipaneelina ja oma taustakuva.
     * Säiliön kannattaa olla piilotettu ({@link #addHidden}). Tyhjä tunniste poistaa näytön työpöydän.
     */
    public void setMonitorDesktop(String monitor, String containerId) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_monitor_desktop" );
        m.put( "monitor", monitor );
        m.put( "container_id", containerId == null ? "" : containerId );
        host.send( m );
    }

    /** Lisää piilotetun olion: ei näy missään paneelissa (käytetään näytön työpöytäsäiliönä); sen lapset näkyvät, kun säiliö on näytön työpöytä. */
    public void addHidden(String id, String parentId, String type, String name) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        m.put( "hidden", true );
        host.send( m );
    }

    /** Asettaa tiedostot järjestelmän leikepöydälle (muut ohjelmat voivat liittää ne; {@code cut} = siirrettäväksi). Vain absoluuttiset polut. */
    public void setClipboard(List<String> files, boolean cut) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "clipboard_set" );
        m.put( "files", files );
        m.put( "cut", cut );
        host.send( m );
    }

    /** Hakee leikepöydän tiedostot; vastaus tulee käsittelijälle (tyhjä lista, jos leikepöydällä ei ole paikallisia tiedostoja). */
    public void getClipboard(Consumer<Clipboard> handler) {
        synchronized (clipboardWaiters) {
            clipboardWaiters.add( handler );
        }
        host.send( new LinkedHashMap<>( Map.of( "action", "clipboard_get" ) ) );
    }

    /** Ikonin valikon oma kohta valittu: (olion tunniste, kohdan tunniste). */
    public void onItemMenu(BiConsumer<String, String> handler) { this.onItemMenu = handler; }

    /** Tyhjän kohdan valikon oma kohta valittu. */
    public void onBackgroundMenu(Consumer<BackgroundAction> handler) { this.onBackground = handler; }

    /**
     * Tiedostoja pudotettiin tiedostonhallinnasta olion ikonille (vain tyypeille, joilla {@link TypeBuilder#acceptsFiles()}): olion
     * tunniste ja tiedostojen absoluuttiset polut (enintään 100, vain paikalliset). Moduuli päättää, mitä niillä tehdään.
     */
    public void onFilesDropped(BiConsumer<String, List<String>> handler) { this.onFiles = handler; }

    /** Ei-säiliön kaksoisklikkaus tai Enter. (Säiliön isäntä avaa itse ikkunaksi.) */
    public void onOpen(Consumer<String> handler) { this.onOpen = handler; }

    /** Pudotus: käsittelijän pitää kutsua {@link Drop#accept()} tai {@link Drop#reject()} täsmälleen kerran. */
    public void onDrop(Consumer<Drop> handler) { this.onDrop = handler; }

    /**
     * Käyttäjä pyysi poistamaan olion (valikko tai Delete). Varmistus ja poisto kuuluvat moduulille. Usean valitun olion
     * poistosta tämä käsittelijä kutsutaan jokaiselle erikseen; käytä {@link #onDeleteRequests}, jos haluat kysyä kerran.
     */
    public void onDeleteRequest(Consumer<String> handler) { this.onDelete = handler; }

    /** Kuten {@link #onDeleteRequest}, mutta saa kaikki yhdellä kertaa poistettavat oliot (yksi pyyntö, yksi varmistus). */
    public void onDeleteRequests(Consumer<List<String>> handler) { this.onDeletes = handler; }

    /**
     * Käyttäjä pyysi vaihtamaan olion nimen (valikon *Nimeä uudelleen…* tai F2): olion tunniste ja ehdotettu nimi. Moduuli päättää:
     * hyväksyessään se kutsuu {@link #rename}; muuten mitään ei tapahdu (isäntä ei muuta nimeä itse).
     */
    public void onRenameRequest(BiConsumer<String, String> handler) { this.onRename = handler; }

    /** Käyttäjä valitsi valikosta "Uusi ..." ja antoi nimen. Moduuli luo olion ({@link #add}). */
    public void onCreateRequest(Consumer<CreateRequest> handler) { this.onCreate = handler; }

    /**
     * Pudotuspyyntö. Hyväksyessään lähetä ensin tilanmuutokset ({@link #move}, {@link #add}) ja sitten
     * {@link #accept()}; hylkäys jättää kaiken ennalleen.
     */
    public final class Drop {
        private final int dropId;
        private final String itemId;
        private final String targetId;
        private final int x;
        private final int y;
        private final boolean copy;
        private final List<DropItem> items;
        private boolean answered;

        private Drop(int dropId, String itemId, String targetId, int x, int y, boolean copy, List<DropItem> items) {
            this.items = items;
            this.dropId = dropId;
            this.itemId = itemId;
            this.targetId = targetId;
            this.x = x;
            this.y = y;
            this.copy = copy;
        }

        /** Raahattu (ensisijainen) olio; usean valitun olion pudotuksessa katso {@link #items()}. */
        public String itemId() { return itemId; }

        /**
         * Kaikki pudotettavat oliot paikkoineen kohteessa (ensimmäinen on {@link #itemId()}); yksi, jos vain yksi olio on valittu.
         * Hyväksy tai hylkää koko pudotus kerralla.
         */
        public List<DropItem> items() { return items; }

        /** Kohdesäiliön tunniste tai {@link DesktopApi#DESKTOP}. */
        public String targetId() { return targetId; }

        public int x() { return x; }

        public int y() { return y; }

        /** Ctrl oli pohjassa: tee kopio siirron sijaan. */
        public boolean copy() { return copy; }

        public void accept() { answer( true ); }

        public void reject() { answer( false ); }

        private void answer(boolean accepted) {
            if (answered) return;
            answered = true;
            Map<String, Object> m = new LinkedHashMap<>();
            m.put( "action", "drop_result" );
            m.put( "drop_id", dropId );
            m.put( "accepted", accepted );
            host.send( m );
        }
    }

    /** Yksi pudotettava olio ja sen paikka kohteessa. */
    public record DropItem(String itemId, int x, int y) { }

    /** Tyhjän kohdan valikon oma kohta: säiliö ({@link #DESKTOP} tai olion tunniste), kohdan tunniste ja klikkauskohta. */
    public record BackgroundAction(String containerId, String id, int x, int y) { }

    /** Yksi näyttö: nimi, paikka ja koko työpöydän koordinaatistossa sekä onko päänäyttö. */
    public record Monitor(String name, int x, int y, int width, int height, boolean primary) { }

    /** Näytöt ja päänäytön nimi. */
    public record Monitors(List<Monitor> list, String primary) { }

    /** Leikepöydän pikanäppäin: {@code op} copy, cut tai paste. */
    public record ClipboardRequest(String op, List<String> items, String containerId) { }

    /** Leikepöydän tiedostot ja onko tarkoitus siirtää (leikattu). */
    public record Clipboard(List<String> files, boolean cut) { }

    /** Pyyntö luoda olio (valikko "Uusi ..."). */
    public record CreateRequest(String parentId, String type, String name, int x, int y) { }

    private static Map<String, Object> item(String action, String id) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", action );
        m.put( "item_id", id );
        return m;
    }

    // --- sisäinen: HostClient välittää tapahtumat ---

    boolean dispatch(String event, Map<String, Object> m) {
        switch (event) {
            case "item_open" -> onOpen.accept( str( m, "item_id" ) );
            case "icon_zoom" -> onZoom.accept( num( m, "direction" ) );
            case "container_open" -> onContainerOpen.accept( str( m, "item_id" ) );
            case "clipboard_request" -> {
                List<String> items = new ArrayList<>();
                if (m.get( "items" ) instanceof List<?> l) for (Object o : l) items.add( String.valueOf( o ) );
                onClipboardRequest.accept( new ClipboardRequest( str( m, "op" ), items, m.containsKey( "container_id" ) ? str( m, "container_id" ) : null ) );
            }
            case "monitors" -> {
                List<Monitor> list = new ArrayList<>();
                if (m.get( "monitors" ) instanceof List<?> l) {
                    for (Object o : l) {
                        if (o instanceof Map<?, ?> mm) list.add( new Monitor( String.valueOf( mm.get( "name" ) ), mm.get( "x" ) instanceof Number x ? x.intValue() : 0,
                                mm.get( "y" ) instanceof Number y ? y.intValue() : 0, mm.get( "width" ) instanceof Number w ? w.intValue() : 0,
                                mm.get( "height" ) instanceof Number h ? h.intValue() : 0, Boolean.TRUE.equals( mm.get( "primary" ) ) ) );
                    }
                }
                monitors = new Monitors( List.copyOf( list ), String.valueOf( m.get( "primary" ) ) );
                onMonitors.accept( monitors );
            }
            case "clipboard" -> {
                List<String> files = new ArrayList<>();
                if (m.get( "files" ) instanceof List<?> l) for (Object o : l) files.add( String.valueOf( o ) );
                Consumer<Clipboard> w;
                synchronized (clipboardWaiters) {
                    w = clipboardWaiters.poll();
                }
                if (w != null) w.accept( new Clipboard( files, Boolean.TRUE.equals( m.get( "cut" ) ) ) );
            }
            case "background_files_dropped" -> {
                List<String> files = new ArrayList<>();
                if (m.get( "files" ) instanceof List<?> l) for (Object o : l) files.add( String.valueOf( o ) );
                onBackgroundFiles.accept( str( m, "container_id" ), files );
            }
            case "item_delete_request" -> {
                List<String> ids = new ArrayList<>();
                if (m.get( "items" ) instanceof List<?> l) for (Object o : l) ids.add( String.valueOf( o ) );
                if (ids.isEmpty()) ids.add( str( m, "item_id" ) );
                if (onDeletes != null) onDeletes.accept( ids );
                else for (String id : ids) onDelete.accept( id );
            }
            case "item_files_dropped" -> {
                List<String> files = new ArrayList<>();
                if (m.get( "files" ) instanceof List<?> l) for (Object o : l) files.add( String.valueOf( o ) );
                onFiles.accept( str( m, "item_id" ), files );
            }
            case "item_rename_request" -> onRename.accept( str( m, "item_id" ), str( m, "name" ) );
            case "item_menu" -> onItemMenu.accept( str( m, "item_id" ), str( m, "id" ) );
            case "background_menu" -> onBackground.accept( new BackgroundAction( str( m, "container_id" ), str( m, "id" ), num( m, "x" ), num( m, "y" ) ) );
            case "item_create_request" -> onCreate.accept( new CreateRequest( str( m, "parent_id" ), str( m, "type" ), str( m, "name" ),
                    num( m, "x" ), num( m, "y" ) ) );
            case "item_drop" -> {
                List<DropItem> items = new ArrayList<>();
                if (m.get( "items" ) instanceof List<?> l) {
                    for (Object o : l) if (o instanceof Map<?, ?> im) items.add( new DropItem( String.valueOf( im.get( "item_id" ) ),
                            im.get( "x" ) instanceof Number x ? x.intValue() : 0, im.get( "y" ) instanceof Number y ? y.intValue() : 0 ) );
                }
                if (items.isEmpty()) items.add( new DropItem( str( m, "item_id" ), num( m, "x" ), num( m, "y" ) ) );
                Drop drop = new Drop( num( m, "drop_id" ), str( m, "item_id" ), str( m, "target_id" ), num( m, "x" ), num( m, "y" ),
                        Boolean.TRUE.equals( m.get( "copy" ) ), List.copyOf( items ) );
                try {
                    onDrop.accept( drop );
                } catch (RuntimeException ex) {
                    drop.reject();   // käsittelijän virhe ei saa jättää isäntää odottamaan
                    throw ex;
                }
            }
            default -> { return false; }
        }
        return true;
    }

    private static String str(Map<String, Object> m, String key) { return String.valueOf( m.get( key ) ); }

    private static int num(Map<String, Object> m, String key) { return m.get( key ) instanceof Number n ? n.intValue() : 0; }
}
