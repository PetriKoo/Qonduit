package pkdesktop;

import java.awt.Point;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.OutputKeys;
import javax.xml.transform.Transformer;
import javax.xml.transform.TransformerFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;

/**
 * Saving the desktop to an XML file and loading it from there.
 *
 * @author petri
 */
public final class DesktopStorage {

    private DesktopStorage() { }

    public static Path defaultPath() {
        return Path.of( System.getProperty( "user.home" ), ".pkdesktop", "desktop.xml" );
    }

    public static void save(DesktopContainer root, Path file) throws Exception {
        Document doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().newDocument();
        Element top = doc.createElement( "desktop" );
        doc.appendChild( top );
        write( doc, top, root );

        Files.createDirectories( file.getParent() );
        Path tmp = file.resolveSibling( file.getFileName() + ".tmp" );
        Transformer t = TransformerFactory.newInstance().newTransformer();
        t.setOutputProperty( OutputKeys.INDENT, "yes" );
        t.setOutputProperty( OutputKeys.ENCODING, "UTF-8" );
        try (OutputStream out = Files.newOutputStream( tmp )) {
            t.transform( new DOMSource( doc ), new StreamResult( out ) );
        }
        Files.move( tmp, file, StandardCopyOption.REPLACE_EXISTING );
    }

    private static void write(Document doc, Element parent, DesktopContainer container) {
        for (DesktopItem item : container.getChildren()) {
            Element e = doc.createElement( "item" );
            e.setAttribute( "type", item.getType().getId() );
            e.setAttribute( "name", item.getName() );
            Point loc = item.getLocation();
            if (loc != null) {
                e.setAttribute( "x", String.valueOf( loc.x ) );
                e.setAttribute( "y", String.valueOf( loc.y ) );
            }
            item.getProperties().forEach( (k, v) -> {
                Element p = doc.createElement( "prop" );
                p.setAttribute( "key", k );
                p.setAttribute( "value", v );
                e.appendChild( p );
            } );
            if (item instanceof DesktopContainer c) write( doc, e, c );
            parent.appendChild( e );
        }
    }

    /** Loads the file's contents into the root. Returns false if the file does not exist or is broken. */
    public static boolean load(Path file, DesktopContainer root) {
        if (!Files.exists( file )) return false;
        try (InputStream in = Files.newInputStream( file )) {
            return load( in, root );
        } catch (Exception ex) {
            System.err.println( "Loading the desktop failed: " + ex );
            return false;
        }
    }

    /** Loads the example desktop shipped with the definition (spec/demo.xml). */
    public static boolean loadDemo(DesktopContainer root) {
        try (InputStream in = SpecFiles.open( "demo.xml" )) {
            return load( in, root );
        } catch (Exception ex) {
            System.err.println( "Loading the example desktop failed: " + ex );
            return false;
        }
    }

    /** Loads from a stream into the root. Invalid content does not stay partly in the root. */
    public static boolean load(InputStream in, DesktopContainer root) {
        try {
            Document doc = SpecFiles.parseXml( in );
            // Read first into a temporary container, so an error does not leave the root half-done
            DesktopContainer temp = new DesktopContainer( "temp", root.getType() );
            read( doc.getDocumentElement(), temp );
            for (DesktopItem item : temp.getChildren()) root.addChild( item );
            return true;
        } catch (Exception ex) {
            System.err.println( "Loading the desktop failed: " + ex );
            return false;
        }
    }

    /** Reads the element's &lt;item&gt; children into the container (SPEC.md chapter 5). */
    public static void read(Element parent, DesktopContainer target) {
        for (Node n = parent.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (!(n instanceof Element e) || !e.getTagName().equals( "item" )) continue;

            boolean hasItems = false;
            for (Node c = e.getFirstChild(); c != null; c = c.getNextSibling()) {
                if (c instanceof Element ce && ce.getTagName().equals( "item" )) hasItems = true;
            }
            String typeId = e.getAttribute( "type" );
            ItemType type = ItemType.bySavedId( typeId );   // an earlier id gives the current type (SPEC.md 4.7)
            if (type == null) {   // an unknown type: the data is kept
                type = hasItems ? ItemType.container( typeId, "" ) : ItemType.of( typeId, "" );
            }

            DesktopItem item = type.create( e.getAttribute( "name" ) );
            item.getProperties().clear();
            for (Node c = e.getFirstChild(); c != null; c = c.getNextSibling()) {
                if (c instanceof Element pe && pe.getTagName().equals( "prop" )) {
                    String key = type.currentFieldName( pe.getAttribute( "key" ) );
                    if (!key.equals( pe.getAttribute( "key" ) ) && item.getProperties().containsKey( key )) key = pe.getAttribute( "key" );   // both saved: keep both
                    item.getProperties().put( key, pe.getAttribute( "value" ) );
                }
            }
            if (e.hasAttribute( "x" ) && e.hasAttribute( "y" )) {
                item.setLocation( new Point( Integer.parseInt( e.getAttribute( "x" ) ), Integer.parseInt( e.getAttribute( "y" ) ) ) );
            }
            if (item instanceof DesktopContainer c) read( e, c );
            target.addChild( item );
        }
    }
}
