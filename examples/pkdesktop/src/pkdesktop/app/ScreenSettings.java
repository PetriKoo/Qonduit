package pkdesktop.app;

import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import pkdesktop.SpecFiles;

/**
 * Täysruudun näkymien tekstit ja ajat (spec/screens.xml). Puuttuva tiedosto tai avain ei kaada: teksti on silloin avain
 * itse ja luku nolla.
 *
 * @author petri
 */
final class ScreenSettings {

    private final Map<String, String> texts = new HashMap<>();
    private final Map<String, Integer> numbers = new HashMap<>();

    static ScreenSettings load() {
        ScreenSettings s = new ScreenSettings();
        try {
            if (SpecFiles.url( "screens.xml" ) == null) return s;
            try (InputStream in = SpecFiles.open( "screens.xml" )) {
                Document doc = SpecFiles.parseXml( in );
                for (Node n = doc.getDocumentElement().getFirstChild(); n != null; n = n.getNextSibling()) {
                    if (!(n instanceof Element e)) continue;
                    if (e.getTagName().equals( "string" )) s.texts.put( e.getAttribute( "key" ), e.getTextContent() );
                    if (e.getTagName().equals( "number" )) s.numbers.put( e.getAttribute( "key" ), Integer.parseInt( e.getAttribute( "value" ).trim() ) );
                }
            }
        } catch (Exception ex) {
            System.err.println( "Näkymien asetusten luku epäonnistui (spec/screens.xml): " + ex );
        }
        return s;
    }

    /** Teksti avaimella; {@code {nimi}} korvataan parametreilla ({@code "nimi", arvo, ...}). */
    String text(String key, String... params) {
        String t = texts.getOrDefault( key, key );
        for (int i = 0; i + 1 < params.length; i += 2) t = t.replace( "{" + params[i] + "}", params[i + 1] );
        return t;
    }

    /** Kaikki tekstit, joiden avain alkaa etuliitteellä (etuliite poistettuna): QML:n {@code host.data.texts}. */
    Map<String, Object> withPrefix(String prefix) {
        Map<String, Object> out = new java.util.LinkedHashMap<>();
        texts.forEach( (k, v) -> { if (k.startsWith( prefix )) out.put( k.substring( prefix.length() ), v ); } );
        return out;
    }

    int number(String key) { return numbers.getOrDefault( key, 0 ); }
}
