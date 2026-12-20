package qonduit.demo;

import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import javax.imageio.ImageIO;
import qonduit.client.DesktopApi;
import qonduit.client.HostClient;

/**
 * The module's own icons: the images are drawn in the program (Java2D) and sent to the host ({@link DesktopApi#defineIcon})
 * without files. Every product gets an icon of its own ({@link DesktopApi#add} with the icon parameter) and the "shop" type
 * an icon for the type.
 * Run while the host is running: {@code java -cp java/dist/qonduit.jar qonduit.demo.IconDemo}
 *
 * @author petri
 */
public class IconDemo {

    private static final String[][] PRODUCTS = { { "Apple", "#E0443E" }, { "Pear", "#7CB518" }, { "Lemon", "#F2C80F" },
        { "Blueberry", "#3B5BDB" }, { "Orange", "#F08C00" } };

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "IconDemo" )) {
            DesktopApi desk = host.desktop();
            desk.defineIcon( "shop", icon( "S", Color.decode( "#495057" ) ) );
            desk.type( "shop" ).label( "shop" ).icon( "shop" ).define();
            desk.type( "product" ).label( "product" ).define();   // no icon for the type: every product has its own
            desk.add( "shop", DesktopApi.DESKTOP, "shop", "Shop", 20, 20 );
            int x = 140;
            for (String[] p : PRODUCTS) {
                desk.defineIcon( "product-" + p[0], icon( p[0].substring( 0, 1 ), Color.decode( p[1] ) ) );
                desk.add( "p-" + p[0], DesktopApi.DESKTOP, "product", p[0], x, 20, "product-" + p[0] );
                x += 110;
            }
            host.run();
        }
    }

    /** A round icon with a letter. */
    static byte[] icon(String letter, Color color) throws IOException {
        BufferedImage img = new BufferedImage( 96, 96, BufferedImage.TYPE_INT_ARGB );
        Graphics2D g = img.createGraphics();
        g.setRenderingHint( RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON );
        g.setColor( color );
        g.fillOval( 4, 4, 88, 88 );
        g.setColor( Color.WHITE );
        g.setFont( new Font( Font.SANS_SERIF, Font.BOLD, 52 ) );
        int w = g.getFontMetrics().stringWidth( letter );
        g.drawString( letter, 48 - w / 2, 66 );
        g.dispose();
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        ImageIO.write( img, "png", out );
        return out.toByteArray();
    }
}
