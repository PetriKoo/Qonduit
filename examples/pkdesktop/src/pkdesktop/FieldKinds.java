package pkdesktop;

import java.util.List;

/**
 * Kenttien lajit (SPEC.md 2.5.2): kenttälomake valitsee muokkaimen ja tarkistuksen lajin mukaan. Arvo on silti aina teksti
 * (luku 3); tarkistus ei estä tallennusta vaan merkitsee virheellisen arvon.
 *
 * @author petri
 */
public final class FieldKinds {

    public static final String TEXT = "text";
    public static final String NUMBER = "number";
    public static final String MULTILINE = "multiline";
    /** Kuvakenttä ({@code <icon-field>}): ei määriteltävissä {@code <field kind>}-attribuutilla. */
    public static final String IMAGE = "image";

    private static final List<String> DECLARABLE = List.of( TEXT, NUMBER, MULTILINE );

    private FieldKinds() { }

    /** Voiko lajin antaa {@code <field kind>}-attribuutissa. */
    public static boolean isKind(String kind) { return DECLARABLE.contains( kind ); }

    /**
     * Tarkistaa arvon lajin mukaan: {@code true}, jos arvo kelpaa. Tyhjä arvo kelpaa aina (kenttä on vain täyttämättä).
     * {@code number}: luku, jonka {@link Numbers#parse} hyväksyy (4.1: pilkku tai piste desimaalierottimena).
     */
    public static boolean isValid(String kind, String value) {
        if (value == null || value.isBlank()) return true;
        return !kind.equals( NUMBER ) || Numbers.parse( value ) != null;
    }
}
