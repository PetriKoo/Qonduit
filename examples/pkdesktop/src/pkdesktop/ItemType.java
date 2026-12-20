package pkdesktop;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;

/**
 * An object's type (e.g. person, product, order) defined in the spec/types.xml file: the icon's name,
 * the default fields, whether the object is a container (and what it accepts), the summary, the drop prompts and the action.
 * This is plain data; the user interface (Qonduit) draws and asks.
 *
 * @author petri
 */
public final class ItemType {

    private static final Map<String, ItemType> REGISTRY = new LinkedHashMap<>();
    private static final Map<String, ItemType> FORMERLY = new LinkedHashMap<>();   // an earlier type id -> the type (SPEC.md 4.7)

    /** A menu entry from the type's definition (types.xml): {@code item}, {@code separator} or {@code header}. */
    public record MenuItem(String kind, String id, String label) { }

    private final String id;
    private final String iconFile;
    private final boolean container;
    private final Set<ItemType> accepted = new LinkedHashSet<>();
    private final List<String> fields = new ArrayList<>();
    private final java.util.Map<String, String> fieldKinds = new java.util.HashMap<>();   // the field's kind (default text)
    private String iconField = "";   // the field whose value is the object's own icon (empty = none)
    private final Set<String> ruleFields = new LinkedHashSet<>();   // the fields the type's rules refer to
    private final Set<String> formerIds = new LinkedHashSet<>();
    private final java.util.Map<String, String> formerFields = new java.util.HashMap<>();   // an earlier field name -> the current one
    private Function<DesktopContainer, String> summary;
    private List<DropPrompts.Ask> dropAsks = List.of();
    private String actionKind = "";
    private List<MenuItem> menu;   // null = the host's default menu (Open, Delete)
    private List<MenuItem> backgroundMenu = List.of();

    private ItemType(String id, String iconFile, boolean container, ItemType... accepts) {
        this.id = id;
        this.iconFile = iconFile;
        this.container = container;
        Collections.addAll( accepted, accepts );
    }

    /** An ordinary object (file-like). */
    public static ItemType of(String id, String iconFile) {
        return new ItemType( id, iconFile, false );
    }

    /** A container (folder-like). Without types it accepts everything. */
    public static ItemType container(String id, String iconFile, ItemType... accepts) {
        return new ItemType( id, iconFile, true, accepts );
    }

    /** Adds accepted types (for a container). */
    public ItemType accepts(ItemType... types) {
        Collections.addAll( accepted, types );
        return this;
    }

    /** The default fields that are created empty for a new object. */
    public ItemType fields(String... names) {
        Collections.addAll( fields, names );
        return this;
    }

    /** A default field with a kind ({@link FieldKinds}: text, number or multiline). */
    public ItemType field(String name, String kind) {
        if (!FieldKinds.isKind( kind )) throw new IllegalArgumentException( "Unknown field kind '" + kind + "' (field " + name + ")" );
        if (!fields.contains( name )) fields.add( name );
        if (!kind.equals( FieldKinds.TEXT )) fieldKinds.put( name, kind );
        return this;
    }

    /** The field's kind: the icon field is {@code image}, otherwise {@code <field kind>} or {@code text}. */
    public String getFieldKind(String name) {
        if (name.equals( iconField ) && !iconField.isEmpty()) return FieldKinds.IMAGE;
        return fieldKinds.getOrDefault( name, FieldKinds.TEXT );
    }

    /** The icon field (SPEC.md 4.6): the field's value is the object's own icon. The field is also added as a default field. */
    public ItemType iconField(String name) {
        iconField = name;
        if (!fields.contains( name )) fields.add( name );
        return this;
    }

    /** The icon field's name, or empty if the type has none. */
    public String getIconField() { return iconField; }

    /** The fields the summary refers to; they belong to the type's definition and cannot be renamed. */
    public ItemType ruleFields(java.util.Collection<String> names) {
        ruleFields.addAll( names );
        return this;
    }

    public Set<String> getRuleFields() { return Collections.unmodifiableSet( ruleFields ); }

    /** The summary the container's window shows of its contents (only for container types). */
    public ItemType summary(Function<DesktopContainer, String> summary) {
        this.summary = summary;
        return this;
    }

    /** The drop hook's prompts (SPEC.md 4.4): run before the object is added to the container. */
    public ItemType dropAsks(List<DropPrompts.Ask> asks) {
        this.dropAsks = List.copyOf( asks );
        return this;
    }

    /** The action's name (e.g. count-report) that the user interface implements (SPEC.md 4.5). */
    public ItemType actionKind(String kind) {
        this.actionKind = kind;
        return this;
    }

    /** The icon's right-click menu (replaces the host's default). */
    public ItemType menu(List<MenuItem> items) {
        this.menu = List.copyOf( items );
        return this;
    }

    /** The container's own entries in the empty-spot menu. */
    public ItemType backgroundMenu(List<MenuItem> items) {
        this.backgroundMenu = List.copyOf( items );
        return this;
    }

    /** An earlier id of the type: a saved desktop that uses it gets this type when loaded (SPEC.md 4.7). */
    public ItemType formerly(String oldId) {
        if (!oldId.isBlank()) formerIds.add( oldId );
        return this;
    }

    /** An earlier name of a field: a saved value under it moves to {@code name} when loaded (SPEC.md 4.7). */
    public ItemType formerField(String oldName, String name) {
        if (!oldName.isBlank()) formerFields.put( oldName, name );
        return this;
    }

    /** The current name of a saved field: an earlier name of this type's field gives the current name, others stay. */
    public String currentFieldName(String savedName) {
        return formerFields.getOrDefault( savedName, savedName );
    }

    /** Adds the type to the registry, from which it can be created and through which saving finds it. */
    public ItemType register() {
        REGISTRY.put( id, this );
        for (String old : formerIds) FORMERLY.putIfAbsent( old, this );
        return this;
    }

    public static ItemType byId(String id) { return REGISTRY.get( id ); }

    /** The type of a saved id: the current id, otherwise an earlier one ({@link #formerly}); null if unknown. */
    public static ItemType bySavedId(String id) {
        ItemType t = REGISTRY.get( id );
        return t != null ? t : FORMERLY.get( id );
    }

    public static List<ItemType> all() { return List.copyOf( REGISTRY.values() ); }

    public String getId() { return id; }

    /** The icon's file name in the spec/icons folder (empty = no image). */
    public String getIconFile() { return iconFile; }

    public boolean isContainer() { return container; }

    public Set<ItemType> getAccepted() { return Collections.unmodifiableSet( accepted ); }

    public List<String> getFields() { return Collections.unmodifiableList( fields ); }

    public Function<DesktopContainer, String> getSummary() { return summary; }

    public List<DropPrompts.Ask> getDropAsks() { return dropAsks; }

    /** The action's name, or empty if the type has no action. */
    public String getActionKind() { return actionKind; }

    /** The icon's menu, or null if the type uses the default. */
    public List<MenuItem> getMenu() { return menu; }

    public List<MenuItem> getBackgroundMenu() { return backgroundMenu; }

    public DesktopItem create(String name) {
        return container ? new DesktopContainer( name, this ) : new DesktopItem( name, this );
    }

    @Override
    public String toString() { return id; }
}
