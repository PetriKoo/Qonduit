package pkdesktop;

import java.util.List;

/**
 * Field kinds (SPEC.md 2.5.2): the field form chooses the editor and the check by the kind. The value is still always text
 * (chapter 3); the check does not prevent saving but marks an invalid value.
 *
 * @author petri
 */
public final class FieldKinds {

    public static final String TEXT = "text";
    public static final String NUMBER = "number";
    public static final String MULTILINE = "multiline";
    /** The icon field ({@code <icon-field>}): cannot be defined with the {@code <field kind>} attribute. */
    public static final String IMAGE = "image";

    private static final List<String> DECLARABLE = List.of( TEXT, NUMBER, MULTILINE );

    private FieldKinds() { }

    /** Whether the kind can be given in the {@code <field kind>} attribute. */
    public static boolean isKind(String kind) { return DECLARABLE.contains( kind ); }

    /**
     * Checks the value by the kind: {@code true} if the value is acceptable. An empty value is always acceptable (the field is just unfilled).
     * {@code number}: a number that {@link Numbers#parse} accepts (4.1: a comma or a point as the decimal separator).
     */
    public static boolean isValid(String kind, String value) {
        if (value == null || value.isBlank()) return true;
        return !kind.equals( NUMBER ) || Numbers.parse( value ) != null;
    }
}
