package pkdesktop;

import java.util.ArrayList;
import java.util.List;
import org.w3c.dom.Element;

/**
 * The drop hook's prompts defined in types.xml (SPEC.md 4.4): the data and its checking logic.
 * Asking belongs to the user interface (the Qonduit module).
 *
 * @author petri
 */
public final class DropPrompts {

    /** One prompt (SPEC.md 4.4). This is plain data; asking belongs to the user interface. */
    public record Ask(String field, boolean positiveNumber, String question, String defaultValue,
                      boolean required, String error) { }

    private DropPrompts() { }

    /** Reads the prompts of an &lt;on-drop&gt; element. */
    public static List<Ask> parseAsks(Element onDrop) {
        List<Ask> asks = new ArrayList<>();
        for (Element a : TypeLoader.children( onDrop, "ask" )) {
            String kind = a.getAttribute( "kind" );
            if (!kind.equals( "text" ) && !kind.equals( "positive-number" )) {
                throw new IllegalArgumentException( "Unknown ask-kind: " + kind );
            }
            asks.add( new Ask( a.getAttribute( "field" ), kind.equals( "positive-number" ),
                    a.getAttribute( "question" ), a.getAttribute( "default" ),
                    !"false".equals( a.getAttribute( "required" ) ),
                    a.hasAttribute( "error" ) ? a.getAttribute( "error" ) : "Invalid value." ) );
        }
        return asks;
    }

    /** The prompt text with {item} and {container} replaced with the names. */
    public static String questionText(Ask ask, DesktopContainer container, DesktopItem item) {
        return ask.question().replace( "{item}", item.getName() ).replace( "{container}", container.getName() );
    }

    /** The input field's initial value: the object field's current value if not empty; otherwise the default. */
    public static String initialValue(Ask ask, DesktopItem item) {
        String current = item.getProperties().getOrDefault( ask.field(), "" );
        return current.isBlank() ? ask.defaultValue() : current;
    }

    /** Whether the answer is acceptable (a positive number, or a required text). */
    public static boolean isValidAnswer(Ask ask, String text) {
        if (ask.positiveNumber()) {
            var n = Numbers.parse( text );
            return n != null && n.signum() > 0;
        }
        return !ask.required() || !text.isBlank();
    }

    /** An accepted answer is saved trimmed in the object's field. */
    public static void storeAnswer(Ask ask, DesktopItem item, String text) {
        item.getProperties().put( ask.field(), text.trim() );
    }
}
