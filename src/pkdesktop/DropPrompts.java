package pkdesktop;

import java.util.ArrayList;
import java.util.List;
import org.w3c.dom.Element;

/**
 * Pudotuskoukun kysymykset, jotka on määritelty types.xml:ssä (SPEC.md 4.4): tieto ja sen tarkistuslogiikka.
 * Kysyminen kuuluu käyttöliittymälle (Qonduit-moduuli).
 *
 * @author petri
 */
public final class DropPrompts {

    /** Yksi kysymys (SPEC.md 4.4). Tämä on pelkkää tietoa; kysyminen kuuluu käyttöliittymälle. */
    public record Ask(String field, boolean positiveNumber, String question, String defaultValue,
                      boolean required, String error) { }

    private DropPrompts() { }

    /** Lukee &lt;on-drop&gt;-elementin kysymykset. */
    public static List<Ask> parseAsks(Element onDrop) {
        List<Ask> asks = new ArrayList<>();
        for (Element a : TypeLoader.children( onDrop, "ask" )) {
            String kind = a.getAttribute( "kind" );
            if (!kind.equals( "text" ) && !kind.equals( "positive-number" )) {
                throw new IllegalArgumentException( "Tuntematon ask-kind: " + kind );
            }
            asks.add( new Ask( a.getAttribute( "field" ), kind.equals( "positive-number" ),
                    a.getAttribute( "question" ), a.getAttribute( "default" ),
                    !"false".equals( a.getAttribute( "required" ) ),
                    a.hasAttribute( "error" ) ? a.getAttribute( "error" ) : "Virheellinen arvo." ) );
        }
        return asks;
    }

    /** Kysymysteksti, jossa {item} ja {container} on korvattu nimillä. */
    public static String questionText(Ask ask, DesktopContainer container, DesktopItem item) {
        return ask.question().replace( "{item}", item.getName() ).replace( "{container}", container.getName() );
    }

    /** Syöttökentän alkuarvo: olion kentän nykyinen arvo, jos ei tyhjä; muuten oletus. */
    public static String initialValue(Ask ask, DesktopItem item) {
        String current = item.getProperties().getOrDefault( ask.field(), "" );
        return current.isBlank() ? ask.defaultValue() : current;
    }

    /** Kelpaako vastaus (positiivinen luku, tai pakollinen teksti). */
    public static boolean isValidAnswer(Ask ask, String text) {
        if (ask.positiveNumber()) {
            var n = Numbers.parse( text );
            return n != null && n.signum() > 0;
        }
        return !ask.required() || !text.isBlank();
    }

    /** Hyväksytty vastaus tallennetaan trimmattuna olion kenttään. */
    public static void storeAnswer(Ask ask, DesktopItem item, String text) {
        item.getProperties().put( ask.field(), text.trim() );
    }
}
