package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NamedNodeMap;
import org.w3c.dom.Node;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;

/**
 * Lukee isännän teeman ja tekstit määrittelykansiosta (spec/theme.xml, spec/strings.xml) ja lähettää ne isännälle
 * (protokolla luku 9). Ulkoasun ja tekstien muuttaminen vaatii vain näiden tiedostojen muokkaamisen.
 *
 * @author petri
 */
final class UiSettings {

    private UiSettings() { }

    /** Lähettää teeman ja kielipaketin, jos tiedostot löytyvät. Virhe tiedostossa ei estä käynnistystä. */
    static void apply(HostClient host) {
        try {
            Map<String, Object> theme = theme();
            if (theme != null) host.ui().setTheme( theme );
        } catch (Exception ex) {
            System.err.println( "Teeman luku epäonnistui (spec/theme.xml): " + ex );
        }
        try {
            Map<String, String> strings = strings();
            if (strings != null) host.ui().setStrings( strings );
        } catch (Exception ex) {
            System.err.println( "Tekstien luku epäonnistui (spec/strings.xml): " + ex );
        }
    }

    static Map<String, Object> theme() throws Exception {
        Document doc = load( "theme.xml" );
        if (doc == null) return null;
        Map<String, Object> theme = new LinkedHashMap<>();
        for (Element section : children( doc.getDocumentElement() )) {
            switch (section.getTagName()) {
                case "colors" -> theme.put( "colors", strings( section ) );
                case "metrics" -> theme.put( "metrics", numbers( section ) );
                case "timing" -> theme.put( "timing", numbers( section ) );
                case "flags" -> theme.put( "flags", booleans( section ) );
                case "font" -> {
                    Map<String, Object> font = new LinkedHashMap<>();
                    if (section.hasAttribute( "family" )) font.put( "family", section.getAttribute( "family" ) );
                    if (section.hasAttribute( "size" )) font.put( "size", Long.parseLong( section.getAttribute( "size" ) ) );
                    theme.put( "font", font );
                }
                case "wallpaper" -> {
                    Map<String, Object> wp = new LinkedHashMap<>();
                    for (Map.Entry<String, String> e : strings( section ).entrySet()) {
                        if (!e.getValue().isEmpty()) wp.put( e.getKey(), e.getValue() );   // tyhjä file ei ole kelvollinen nimi
                    }
                    List<Map<String, Object>> glows = new ArrayList<>();
                    for (Element g : children( section )) {
                        if (!g.getTagName().equals( "glow" )) continue;
                        Map<String, Object> glow = new LinkedHashMap<>();
                        glow.put( "x", Double.parseDouble( g.getAttribute( "x" ) ) );
                        glow.put( "y", Double.parseDouble( g.getAttribute( "y" ) ) );
                        glow.put( "radius", Double.parseDouble( g.getAttribute( "radius" ) ) );
                        glow.put( "color", g.getAttribute( "color" ) );
                        glows.add( glow );
                    }
                    wp.put( "glows", glows );
                    theme.put( "wallpaper", wp );
                }
                default -> throw new IllegalArgumentException( "Tuntematon teeman osa: " + section.getTagName() );
            }
        }
        return theme;
    }

    static Map<String, String> strings() throws Exception {
        Document doc = load( "strings.xml" );
        if (doc == null) return null;
        Map<String, String> strings = new LinkedHashMap<>();
        for (Element s : children( doc.getDocumentElement() )) {
            if (s.getTagName().equals( "string" )) strings.put( s.getAttribute( "key" ), s.getTextContent() );
        }
        return strings;
    }

    private static Document load(String name) throws Exception {
        if (SpecFiles.url( name ) == null) return null;
        try (InputStream in = SpecFiles.open( name )) {
            return SpecFiles.parseXml( in );
        } catch (IOException ex) {
            return null;
        }
    }

    private static List<Element> children(Element parent) {
        List<Element> list = new ArrayList<>();
        for (Node n = parent.getFirstChild(); n != null; n = n.getNextSibling()) if (n instanceof Element e) list.add( e );
        return list;
    }

    private static Map<String, String> strings(Element e) {
        Map<String, String> map = new LinkedHashMap<>();
        NamedNodeMap attrs = e.getAttributes();
        for (int i = 0; i < attrs.getLength(); i++) map.put( attrs.item( i ).getNodeName(), attrs.item( i ).getNodeValue() );
        return map;
    }

    private static Map<String, Object> numbers(Element e) {
        Map<String, Object> map = new LinkedHashMap<>();
        for (Map.Entry<String, String> a : strings( e ).entrySet()) map.put( a.getKey(), Long.parseLong( a.getValue().trim() ) );
        return map;
    }

    private static Map<String, Object> booleans(Element e) {
        Map<String, Object> map = new LinkedHashMap<>();
        for (Map.Entry<String, String> a : strings( e ).entrySet()) map.put( a.getKey(), Boolean.parseBoolean( a.getValue().trim() ) );
        return map;
    }
}
