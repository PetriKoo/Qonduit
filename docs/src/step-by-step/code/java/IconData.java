package pkdesktop.app;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import java.util.List;
import java.util.Map;

/**
 * Turns an icon name from a .desktop file into a data: URL that a QML Image can show. QML cannot read files (the sandbox blocks file: URLs),
 * so the module reads the PNG and sends its bytes. Only PNG is handled here; an unknown icon gives null and the QML shows the program's name instead.
 */
final class IconData {

    private static final List<String> SIZES = List.of( "48x48", "64x64", "32x32", "128x128", "256x256", "24x24", "scalable" );

    private IconData() { }

    static String dataUrl(String icon, Map<String, String> env) {
        if (icon == null || icon.isBlank()) return null;
        Path file = find( icon, env );
        if (file == null) return null;
        try {
            if (Files.size( file ) > 512 * 1024) return null;
            return "data:image/png;base64," + Base64.getEncoder().encodeToString( Files.readAllBytes( file ) );
        } catch (IOException ex) {
            return null;
        }
    }

    private static Path find(String icon, Map<String, String> env) {
        if (icon.startsWith( "/" )) return icon.endsWith( ".png" ) && Files.isRegularFile( Path.of( icon ) ) ? Path.of( icon ) : null;
        String home = env.getOrDefault( "HOME", System.getProperty( "user.home" ) );
        String dataHome = env.getOrDefault( "XDG_DATA_HOME", home + "/.local/share" );
        for (String base : List.of( dataHome, "/usr/local/share", "/usr/share" )) {
            for (String size : SIZES) {
                Path p = Path.of( base, "icons", "hicolor", size, "apps", icon + ".png" );
                if (Files.isRegularFile( p )) return p;
            }
            Path pix = Path.of( base, "pixmaps", icon + ".png" );
            if (Files.isRegularFile( pix )) return pix;
        }
        return null;
    }
}
