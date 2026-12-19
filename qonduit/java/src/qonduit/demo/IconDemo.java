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
 * Moduulin omat kuvakkeet: kuvat piirretään ohjelmassa (Java2D) ja lähetetään isännälle ({@link DesktopApi#defineIcon}) ilman
 * tiedostoja. Jokainen tuote saa oman kuvakkeensa ({@link DesktopApi#add} icon-parametrilla) ja "Kauppa"-tyyppi tyypin oman.
 * Suorita isännän ollessa käynnissä: {@code java -cp dist/PKDesktop.jar qonduit.demo.IconDemo}
 *
 * @author petri
 */
public class IconDemo {

    private static final String[][] PRODUCTS = { { "Omena", "#E0443E" }, { "Päärynä", "#7CB518" }, { "Sitruuna", "#F2C80F" },
        { "Mustikka", "#3B5BDB" }, { "Appelsiini", "#F08C00" } };

    public static void main(String[] args) throws IOException {
        try (HostClient host = HostClient.connect( "Kuvakedemo" )) {
            DesktopApi desk = host.desktop();
            desk.defineIcon( "kauppa", icon( "K", Color.decode( "#495057" ) ) );
            desk.type( "kauppa" ).label( "kauppa" ).icon( "kauppa" ).define();
            desk.type( "tuote" ).label( "tuote" ).define();   // ei tyypin kuvaketta: jokaisella tuotteella on oma
            desk.add( "shop", DesktopApi.DESKTOP, "kauppa", "Kauppa", 20, 20 );
            int x = 140;
            for (String[] p : PRODUCTS) {
                desk.defineIcon( "tuote-" + p[0], icon( p[0].substring( 0, 1 ), Color.decode( p[1] ) ) );
                desk.add( "p-" + p[0], DesktopApi.DESKTOP, "tuote", p[0], x, 20, "tuote-" + p[0] );
                x += 110;
            }
            host.run();
        }
    }

    /** Pyöreä kuvake, jossa on kirjain. */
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
