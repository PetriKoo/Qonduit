package pkdesktop;

import java.io.InputStream;
import java.math.BigDecimal;
import org.w3c.dom.Document;
import org.w3c.dom.Element;

/**
 * Ajaa spec/conformance.xml:n kielestä riippumattomat testitapaukset Java-toteutusta vasten.
 * Aja projektin juuresta: java -cp build/classes pkdesktop.ConformanceTest
 *
 * @author petri
 */
public class ConformanceTest {

    private static int passed = 0;
    private static int failed = 0;

    public static void main(String[] args) throws Exception {
        TypeLoader.load();
        Document doc;
        try (InputStream in = SpecFiles.open( "conformance.xml" )) {
            doc = SpecFiles.parseXml( in );
        }
        Element root = doc.getDocumentElement();

        for (Element e : TypeLoader.children( root, "parse" )) {
            BigDecimal got = Numbers.parse( e.getAttribute( "input" ) );
            String expect = e.getAttribute( "expect" );
            boolean ok = expect.equals( "invalid" ) ? got == null : got != null && got.compareTo( new BigDecimal( expect ) ) == 0;
            check( ok, "parse '" + e.getAttribute( "input" ) + "'", expect, String.valueOf( got ) );
        }
        for (Element e : TypeLoader.children( root, "format" )) {
            String got = Numbers.format( new BigDecimal( e.getAttribute( "value" ) ), e.getAttribute( "as" ) );
            check( got.equals( e.getAttribute( "expect" ) ), "format " + e.getAttribute( "value" ) + " as " + e.getAttribute( "as" ),
                    e.getAttribute( "expect" ), got );
        }
        for (Element e : TypeLoader.children( root, "password-hash" )) {
            byte[] hash = UserStore.hashPassword( e.getAttribute( "password" ).toCharArray(),
                    java.util.Base64.getDecoder().decode( e.getAttribute( "salt" ) ), Integer.parseInt( e.getAttribute( "iterations" ) ) );
            String got = java.util.Base64.getEncoder().encodeToString( hash );
            check( got.equals( e.getAttribute( "expect" ) ), "password-hash '" + e.getAttribute( "password" ) + "'", e.getAttribute( "expect" ), got );
        }
        for (Element e : TypeLoader.children( root, "valid-username" )) {
            boolean got = UserStore.isValidName( e.getAttribute( "input" ) );
            check( got == Boolean.parseBoolean( e.getAttribute( "expect" ) ), "valid-username '" + e.getAttribute( "input" ) + "'",
                    e.getAttribute( "expect" ), String.valueOf( got ) );
        }
        for (Element e : TypeLoader.children( root, "summary-case" )) {
            DesktopContainer c = (DesktopContainer) ItemType.byId( e.getAttribute( "container-type" ) ).create( "test" );
            DesktopStorage.read( e, c );
            String got = c.getType().getSummary().apply( c );
            check( got.equals( text( e ) ), "summary " + c.getType().getId(), text( e ), got );
        }
        for (Element e : TypeLoader.children( root, "report-case" )) {
            DesktopContainer c = new DesktopContainer( "Työpöytä", TypeLoader.ROOT );
            DesktopStorage.read( e, c );
            String got = Actions.reportText( c );
            check( got.equals( text( e ) ), "report", text( e ), got );
        }

        for (Element e : TypeLoader.children( root, "item-name" )) {
            String got = Renaming.itemName( e.getAttribute( "input" ) );
            String expect = e.getAttribute( "expect" );
            check( expect.equals( "invalid" ) ? got == null : expect.equals( got ), "item-name '" + e.getAttribute( "input" ) + "'", expect, String.valueOf( got ) );
        }
        for (Element e : TypeLoader.children( root, "field-name" )) {
            String got = Renaming.fieldName( e.getAttribute( "input" ) );
            String expect = e.getAttribute( "expect" );
            check( expect.equals( "invalid" ) ? got == null : expect.equals( got ), "field-name '" + e.getAttribute( "input" ) + "'", expect, String.valueOf( got ) );
        }
        for (Element e : TypeLoader.children( root, "field-rename" )) {
            DesktopItem item = ItemType.byId( e.getAttribute( "type" ) ).create( "test" );
            if (e.hasAttribute( "extra" )) for (String f : e.getAttribute( "extra" ).split( "," )) item.getProperties().put( f, "v:" + f );
            Renaming.Result got = Renaming.renameField( item, e.getAttribute( "from" ), e.getAttribute( "to" ) );
            String expect = e.getAttribute( "expect" );
            boolean ok = got.name().equalsIgnoreCase( expect );
            if (ok && e.hasAttribute( "order" )) {
                String order = String.join( ",", item.getProperties().keySet() );
                ok = order.equals( e.getAttribute( "order" ) ) && item.getProperties().get( e.getAttribute( "to" ).trim() ) != null
                        && item.getProperties().get( e.getAttribute( "to" ).trim() ).equals( "v:" + e.getAttribute( "from" ) );
                check( ok, "field-rename järjestys ja arvo " + e.getAttribute( "from" ) + " → " + e.getAttribute( "to" ), e.getAttribute( "order" ), order );
                continue;
            }
            check( ok, "field-rename " + e.getAttribute( "from" ) + " → " + e.getAttribute( "to" ), expect, got.name() );
        }

        for (Element e : TypeLoader.children( root, "item-icon" )) {
            DesktopItem item = ItemType.byId( e.getAttribute( "type" ) ).create( "test" );
            item.getProperties().put( "Kuva", e.getAttribute( "value" ) );   // tyypeillä ilman kuvakekenttää tämä ei vaikuta mihinkään
            String got = item.getIconName();
            check( got.equals( e.getAttribute( "expect" ) ), "item-icon " + e.getAttribute( "type" ) + " '" + e.getAttribute( "value" ) + "'", e.getAttribute( "expect" ), got );
        }

        for (Element e : TypeLoader.children( root, "field-kind" )) {
            String got = ItemType.byId( e.getAttribute( "type" ) ).getFieldKind( e.getAttribute( "field" ) );
            check( got.equals( e.getAttribute( "expect" ) ), "field-kind " + e.getAttribute( "type" ) + "." + e.getAttribute( "field" ), e.getAttribute( "expect" ), got );
        }
        for (Element e : TypeLoader.children( root, "field-valid" )) {
            boolean got = FieldKinds.isValid( ItemType.byId( e.getAttribute( "type" ) ).getFieldKind( e.getAttribute( "field" ) ), e.getAttribute( "value" ) );
            check( got == Boolean.parseBoolean( e.getAttribute( "expect" ) ), "field-valid " + e.getAttribute( "field" ) + " '" + e.getAttribute( "value" ) + "'",
                    e.getAttribute( "expect" ), String.valueOf( got ) );
        }

        System.out.println( passed + " läpi, " + failed + " epäonnistui" );
        if (failed > 0) System.exit( 1 );
    }

    private static String text(Element caseElement) {
        return TypeLoader.children( caseElement, "expect" ).get( 0 ).getTextContent();
    }

    private static void check(boolean ok, String name, String expected, String got) {
        if (ok) {
            passed++;
        } else {
            failed++;
            System.out.println( "VIRHE " + name + "\n  odotettu: [" + expected + "]\n  saatu:    [" + got + "]" );
        }
    }
}
