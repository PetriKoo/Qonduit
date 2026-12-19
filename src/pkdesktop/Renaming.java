package pkdesktop;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;

/**
 * Olioiden ja kenttien uudelleennimeämisen säännöt (SPEC.md 2.9): nimien normalisointi ja tarkistus sekä kentän nimeäminen
 * uudelleen kenttäjärjestystä säilyttäen. Tyypin määrittelyyn kuuluvia kenttiä (types.xml:n {@code <field>}, kysymykset ja
 * yhteenvedot) ei voi nimetä uudelleen, koska säännöt viittaavat niihin nimellä.
 *
 * @author petri
 */
public final class Renaming {

    public static final int MAX_ITEM_NAME = 128;
    public static final int MAX_FIELD_NAME = 64;

    /** Kentän uudelleennimeämisen tulos. */
    public enum Result { OK, UNCHANGED, INVALID, MISSING, RESERVED, EXISTS }

    private Renaming() { }

    /** Olion nimi trimmattuna, tai null, jos se on tyhjä, liian pitkä tai sisältää ohjausmerkkejä. */
    public static String itemName(String input) { return clean( input, MAX_ITEM_NAME ); }

    /** Kentän nimi trimmattuna, tai null, jos se on virheellinen (kuten {@link #itemName}, enintään 64 merkkiä). */
    public static String fieldName(String input) { return clean( input, MAX_FIELD_NAME ); }

    private static String clean(String input, int max) {
        if (input == null) return null;
        String s = input.trim();
        if (s.isEmpty() || s.codePointCount( 0, s.length() ) > max) return null;
        for (int i = 0; i < s.length(); i++) if (Character.isISOControl( s.charAt( i ) )) return null;
        return s;
    }

    /** Kentät, jotka kuuluvat jonkin tyypin määrittelyyn (oletuskentät, pudotuskysymykset, yhteenvedot): kiinteitä. */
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

    /** Voiko kentän nimen vaihtaa (ei kuulu tyypin määrittelyyn). */
    public static boolean canRename(String field) { return !reservedFields().contains( field ); }

    /**
     * Nimeää olion kentän uudelleen niin, että kenttien järjestys säilyy ja arvo seuraa mukana. Järjestys tarkistuksessa:
     * uusi nimi virheellinen, vanhaa kenttää ei ole, nimi ei muutu, vanha tai uusi nimi kuuluu tyypin määrittelyyn,
     * uusi nimi on jo käytössä.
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
