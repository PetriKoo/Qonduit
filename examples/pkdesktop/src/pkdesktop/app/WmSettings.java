package pkdesktop.app;

import java.io.InputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;
import qonduit.client.WmRule;

/**
 * Lukee muiden ohjelmien ikkunoiden säännöt tiedostosta spec/windows.xml ja lähettää ne isännälle
 * (protokolla luku 12.3). Säännön muuttaminen vaatii vain tiedoston muokkaamisen.
 *
 * @author petri
 */
final class WmSettings {

    private WmSettings() { }

    /** Lähettää säännöt, jos tiedosto löytyy. Virhe tiedostossa ei estä käynnistystä; ikkunanhallinnan puuttuminen on hiljaista. */
    static void apply(HostClient host) {
        try {
            List<Map<String, Object>> rules = rules();
            if (rules != null) host.wm().setRules( rules );
        } catch (Exception ex) {
            System.err.println( "Ikkunasääntöjen luku epäonnistui (spec/windows.xml): " + ex );
        }
    }

    static List<Map<String, Object>> rules() throws Exception {
        if (SpecFiles.url( "windows.xml" ) == null) return null;
        Document doc;
        try (InputStream in = SpecFiles.open( "windows.xml" )) {
            doc = SpecFiles.parseXml( in );
        }
        List<Map<String, Object>> rules = new ArrayList<>();
        for (Node n = doc.getDocumentElement().getFirstChild(); n != null; n = n.getNextSibling()) {
            if (!(n instanceof Element e) || !e.getTagName().equals( "rule" )) continue;
            WmRule r = WmRule.match();
            if (e.hasAttribute( "class" )) r.windowClass( e.getAttribute( "class" ) );
            if (e.hasAttribute( "title_contains" )) r.titleContains( e.getAttribute( "title_contains" ) );
            if (e.hasAttribute( "type" )) r.windowType( e.getAttribute( "type" ) );
            Map<String, Object> m = new LinkedHashMap<>( r.toMap() );
            for (String key : new String[] { "place", "state" }) if (e.hasAttribute( key )) m.put( key, e.getAttribute( key ) );
            for (String key : new String[] { "x", "y", "width", "height" }) if (e.hasAttribute( key )) m.put( key, Integer.parseInt( e.getAttribute( key ).trim() ) );
            for (String key : new String[] { "decorated", "taskbar" }) if (e.hasAttribute( key )) m.put( key, Boolean.parseBoolean( e.getAttribute( key ).trim() ) );
            rules.add( m );
        }
        return rules;
    }
}
