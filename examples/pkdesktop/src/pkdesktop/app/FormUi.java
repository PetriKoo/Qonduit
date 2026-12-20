package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import pkdesktop.DesktopItem;
import pkdesktop.FieldKinds;
import pkdesktop.Renaming;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * An object's field form as QML (spec/qml/form.qml): editing fields, adding, renaming in place, deleting with undo,
 * the check by kind (SPEC.md 2.5.2) and the icon field's preview. The QML draws and passes the events; all rules and saving are here.
 * The state is updated to the QML with {@code host.data}: a structural change (adding, renaming, deleting, undo) sends the whole field list,
 * an ordinary edit only the errors and previews, so the focus does not get lost while typing.
 *
 * @author petri
 */
final class FormUi {

    private final HostClient host;
    private final ScreenSettings texts;
    private final ItemIcons icons;
    private final DesktopItem item;
    private final Consumer<DesktopItem> afterEdit;
    private final Runnable onClosed;
    private HostWindow window;
    private int structureNonce;
    private int savedNonce;
    private int undoNonce;
    private int addNonce;
    private String undoKey = "";
    private String undoValue = "";
    private int undoIndex;

    FormUi(HostClient host, ScreenSettings texts, ItemIcons icons, String itemId, DesktopItem item, Consumer<DesktopItem> afterEdit, Runnable onClosed) {
        this.host = host;
        this.texts = texts;
        this.icons = icons;
        this.item = item;
        this.afterEdit = afterEdit;
        this.onClosed = onClosed;
        this.windowId = "form-" + itemId;
    }

    private final String windowId;

    /** Opens the form. The type's fields always show: a missing field is added empty. */
    void open() {
        for (String field : item.getType().getFields()) item.getProperties().putIfAbsent( field, "" );
        int n = item.getProperties().size();
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "colors", QmlTheme.colors() );
        data.put( "texts", texts.withPrefix( "form." ) );
        data.put( "heading", item.getName() );
        data.put( "undo", Map.of( "key", "" ) );
        data.put( "undoNonce", 0 );
        data.put( "savedNonce", 0 );
        data.put( "addNonce", 0 );
        data.putAll( structure( item.getProperties().keySet().stream().findFirst().orElse( "" ) ) );
        HostWindow w = host.window( windowId, title() ).size( 480, Math.min( 620, 230 + 82 * n ) )
                .add( Ui.qml( "ui", qml() ).data( data ) );
        w.onQmlEvent( "ui", this::onEvent );
        w.onQmlError( "ui", msg -> System.err.println( "QML error (form): " + msg ) );
        w.onClose( onClosed );
        window = w;
        w.show();
    }

    void close() {
        if (window != null) {
            HostWindow w = window;
            window = null;
            w.close();
        }
    }

    /** The object's name changed: the window's title and the form's title row. */
    void renamed() {
        if (window == null) return;
        window.setTitle( title() );
        window.setQmlData( "ui", "heading", item.getName() );
    }

    /** The field values changed elsewhere (e.g. an image drop): sends the whole list again. */
    void refresh() {
        if (window != null) window.setQmlData( "ui", structure( "" ) );
    }

    private String title() { return item.getName() + " (" + item.getType().getId() + ")"; }

    private static String qml() {
        try (InputStream in = SpecFiles.open( "qml/form.qml" )) {
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( "spec/qml/form.qml is missing: " + ex.getMessage(), ex );
        }
    }

    // --- the state for the QML ---

    private List<Map<String, Object>> fieldList() {
        List<Map<String, Object>> list = new ArrayList<>();
        for (Map.Entry<String, String> e : item.getProperties().entrySet()) {
            Map<String, Object> f = new LinkedHashMap<>();
            f.put( "key", e.getKey() );
            f.put( "value", e.getValue() );
            f.put( "kind", item.getType().getFieldKind( e.getKey() ) );
            f.put( "fixed", !Renaming.canRename( e.getKey() ) );
            list.add( f );
        }
        return list;
    }

    private Map<String, Object> errors() {
        Map<String, Object> errors = new LinkedHashMap<>();
        for (Map.Entry<String, String> e : item.getProperties().entrySet()) {
            if (!FieldKinds.isValid( item.getType().getFieldKind( e.getKey() ), e.getValue() )) errors.put( e.getKey(), texts.text( "form.invalid_number" ) );
        }
        return errors;
    }

    private Map<String, Object> previews() {
        Map<String, Object> previews = new LinkedHashMap<>();
        String field = item.getType().getIconField();
        if (!field.isEmpty()) previews.put( field, icons.thumbnail( item.getProperties().get( field ) ) );
        return previews;
    }

    /** The state of a structural change: the field list, errors, previews and empty error messages; {@code focusKey} gets the focus. */
    private Map<String, Object> structure(String focusKey) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "fields", fieldList() );
        m.put( "errors", errors() );
        m.put( "previews", previews() );
        m.put( "renameError", Map.of( "key", "", "message", "" ) );
        m.put( "addError", "" );
        m.put( "focusKey", focusKey );
        m.put( "structureNonce", ++structureNonce );
        return m;
    }

    private void saved(Map<String, Object> extra) {
        Map<String, Object> m = new LinkedHashMap<>( extra );
        m.put( "savedNonce", ++savedNonce );
        window.setQmlData( "ui", m );
    }

    // --- events ---

    private static String str(Object map, String key) {
        return map instanceof Map<?, ?> m && m.get( key ) != null ? m.get( key ).toString() : "";
    }

    private void onEvent(String name, Object value) {
        if (window == null) return;
        switch (name) {
            case "edit" -> edit( str( value, "key" ), str( value, "value" ) );
            case "add" -> add( str( value, "name" ), str( value, "value" ) );
            case "rename" -> rename( str( value, "key" ), str( value, "name" ) );
            case "delete" -> delete( str( value, "key" ) );
            case "undo" -> undo();
            default -> { }
        }
    }

    /** A value change: written at once to the object and saved; the errors and the preview are updated, the focus stays. */
    private void edit(String key, String value) {
        if (!item.getProperties().containsKey( key )) return;
        item.getProperties().put( key, value );
        afterEdit.accept( item );
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "errors", errors() );
        m.put( "previews", previews() );
        saved( m );
    }

    private void add(String name, String value) {
        String key = Renaming.fieldName( name );
        String problem = null;
        if (key == null) problem = texts.text( "form.error_invalid" );
        else if (item.getProperties().containsKey( key )) problem = texts.text( "form.error_exists", "field", key );
        else if (Renaming.reservedFields().contains( key )) problem = texts.text( "form.error_reserved" );
        if (problem != null) {
            window.setQmlData( "ui", "addError", problem );
            return;
        }
        item.getProperties().put( key, value );
        afterEdit.accept( item );
        Map<String, Object> m = structure( key );
        m.put( "addNonce", ++addNonce );
        saved( m );
    }

    private void rename(String key, String name) {
        Renaming.Result result = Renaming.renameField( item, key, name );
        String problem = switch (result) {
            case OK, UNCHANGED -> null;
            case INVALID -> texts.text( "form.error_invalid" );
            case MISSING -> texts.text( "form.error_missing" );
            case RESERVED -> texts.text( "form.error_reserved" );
            case EXISTS -> texts.text( "form.error_exists", "field", name.trim() );
        };
        if (problem != null) {
            window.setQmlData( "ui", "renameError", Map.of( "key", key, "message", problem ) );
            return;
        }
        if (result == Renaming.Result.OK) {
            afterEdit.accept( item );
            saved( structure( Renaming.fieldName( name ) ) );
        } else {
            window.setQmlData( "ui", structure( key ) );   // no change: the renaming state off
        }
    }

    private void delete(String key) {
        if (!item.getProperties().containsKey( key ) || !Renaming.canRename( key )) return;   // a type field cannot be deleted
        undoIndex = new ArrayList<>( item.getProperties().keySet() ).indexOf( key );
        undoKey = key;
        undoValue = item.getProperties().remove( key );
        afterEdit.accept( item );
        Map<String, Object> m = structure( "" );
        m.put( "undo", Map.of( "key", key ) );
        m.put( "undoNonce", ++undoNonce );
        saved( m );
    }

    private void undo() {
        if (undoKey.isEmpty() || item.getProperties().containsKey( undoKey )) return;
        Map<String, String> restored = new LinkedHashMap<>();
        int i = 0;
        for (Map.Entry<String, String> e : item.getProperties().entrySet()) {
            if (i++ == undoIndex) restored.put( undoKey, undoValue );
            restored.put( e.getKey(), e.getValue() );
        }
        restored.putIfAbsent( undoKey, undoValue );   // deleted as the last one
        String key = undoKey;
        undoKey = "";
        item.getProperties().clear();
        item.getProperties().putAll( restored );
        afterEdit.accept( item );
        Map<String, Object> m = structure( key );
        m.put( "undo", Map.of( "key", "" ) );
        m.put( "undoNonce", ++undoNonce );
        saved( m );
    }
}
