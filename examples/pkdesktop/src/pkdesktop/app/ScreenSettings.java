package pkdesktop.app;

import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import pkdesktop.SpecFiles;

/**
 * The texts and times of the full-screen views (spec/screens.xml). A missing file or key does not crash: the text is then the key
 * itself and the number zero.
 *
 * @author petri
 */
final class ScreenSettings {

    private final Map<String, String> texts = new HashMap<>();
    private final Map<String, Integer> numbers = new HashMap<>();

    static ScreenSettings load() {
        ScreenSettings s = new ScreenSettings();
        // The shipped texts first, then the user's own file over them: a key missing from an older own file gets the default
        java.net.URL shipped = SpecFiles.shippedUrl( "screens.xml" ), used = SpecFiles.url( "screens.xml" );
        if (shipped != null && !shipped.equals( used )) s.read( shipped );
        if (used != null) s.read( used );
        return s;
    }

    private void read(java.net.URL url) {
        try (InputStream in = url.openStream()) {
            Document doc = SpecFiles.parseXml( in );
            for (Node n = doc.getDocumentElement().getFirstChild(); n != null; n = n.getNextSibling()) {
                if (!(n instanceof Element e)) continue;
                if (e.getTagName().equals( "string" )) texts.put( e.getAttribute( "key" ), e.getTextContent() );
                if (e.getTagName().equals( "number" )) numbers.put( e.getAttribute( "key" ), Integer.parseInt( e.getAttribute( "value" ).trim() ) );
            }
        } catch (Exception ex) {
            System.err.println( "Reading the view settings failed (" + url + "): " + ex );
        }
    }

    /** A text by key; {@code {name}} is replaced with the parameters ({@code "name", value, ...}). */
    String text(String key, String... params) {
        String t = texts.getOrDefault( key, key );
        for (int i = 0; i + 1 < params.length; i += 2) t = t.replace( "{" + params[i] + "}", params[i + 1] );
        return t;
    }

    /** All texts whose key starts with the prefix (the prefix removed): the QML's {@code host.data.texts}. */
    Map<String, Object> withPrefix(String prefix) {
        Map<String, Object> out = new java.util.LinkedHashMap<>();
        texts.forEach( (k, v) -> { if (k.startsWith( prefix )) out.put( k.substring( prefix.length() ), v ); } );
        return out;
    }

    int number(String key) { return numbers.getOrDefault( key, 0 ); }
}
