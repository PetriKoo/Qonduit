package pkdesktop;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;

/**
 * The rules of renaming objects and fields (SPEC.md 2.9): normalizing and checking names, and renaming a field
 * while keeping the field order. Fields that belong to a type's definition (types.xml's {@code <field>}, the prompts and
 * the summaries) cannot be renamed, because the rules refer to them by name.
 *
 * @author petri
 */
public final class Renaming {

    public static final int MAX_ITEM_NAME = 128;
    public static final int MAX_FIELD_NAME = 64;

    /** The result of renaming a field. */
    public enum Result { OK, UNCHANGED, INVALID, MISSING, RESERVED, EXISTS }

    private Renaming() { }

    /** The object's name trimmed, or null if it is empty, too long or contains control characters. */
    public static String itemName(String input) { return clean( input, MAX_ITEM_NAME ); }

    /** The field's name trimmed, or null if it is invalid (like {@link #itemName}, at most 64 characters). */
    public static String fieldName(String input) { return clean( input, MAX_FIELD_NAME ); }

    private static String clean(String input, int max) {
        if (input == null) return null;
        String s = input.trim();
        if (s.isEmpty() || s.codePointCount( 0, s.length() ) > max) return null;
        for (int i = 0; i < s.length(); i++) if (Character.isISOControl( s.charAt( i ) )) return null;
        return s;
    }

    /** The fields that belong to some type's definition (default fields, drop prompts, summaries): fixed. */
    public static Set<String> reservedFields() {
        Set<String> set = new LinkedHashSet<>();
        for (ItemType t : ItemType.all()) {
            set.addAll( t.getFields() );
            set.addAll( t.getRuleFields() );
            if (!t.getIconField().isEmpty()) set.add( t.getIconField() );
            for (DropPrompts.Ask a : t.getDropAsks()) set.add( a.field() );
        }
        return set;
    }

    /** Whether the field's name can be changed (does not belong to a type's definition). */
    public static boolean canRename(String field) { return !reservedFields().contains( field ); }

    /**
     * Renames an object's field so that the order of the fields is kept and the value follows. The order of the checks:
     * the new name is invalid, the old field does not exist, the name does not change, the old or the new name belongs to a type's definition,
     * the new name is already in use.
     */
    public static Result renameField(DesktopItem item, String oldName, String newName) {
        String to = fieldName( newName );
        if (to == null) return Result.INVALID;
        Map<String, String> props = item.getProperties();
        if (!props.containsKey( oldName )) return Result.MISSING;
        if (to.equals( oldName )) return Result.UNCHANGED;
        Set<String> reserved = reservedFields();
        if (reserved.contains( oldName ) || reserved.contains( to )) return Result.RESERVED;
        if (props.containsKey( to )) return Result.EXISTS;
        Map<String, String> renamed = new LinkedHashMap<>();
        for (Map.Entry<String, String> e : props.entrySet()) renamed.put( e.getKey().equals( oldName ) ? to : e.getKey(), e.getValue() );
        props.clear();
        props.putAll( renamed );
        return Result.OK;
    }
}
