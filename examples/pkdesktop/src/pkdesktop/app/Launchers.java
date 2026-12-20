package pkdesktop.app;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import qonduit.client.HostClient;
import qonduit.client.Json;

/**
 * The start menu's modules: the files {@code ~/.config/qonduit/modules/*.json}
 * ({@code {"name":"Inventory","command":["java","-jar","..."],"cwd":"..."}}). The module is started as a separate
 * process, which is given the host's socket in the environment variable {@code QONDUIT_SOCKET}.
 *
 * @author petri
 */
final class Launchers {

    /** One module to start. */
    record Launcher(String name, List<String> command, String cwd) {

        void start() throws IOException {
            ProcessBuilder pb = new ProcessBuilder( command );
            if (cwd != null && !cwd.isBlank()) pb.directory( new File( cwd ) );
            pb.environment().put( "QONDUIT_SOCKET", HostClient.defaultSocket().toString() );
            pb.inheritIO();
            pb.start();
        }
    }

    private Launchers() { }

    static Path directory() {
        String xdg = System.getenv( "XDG_CONFIG_HOME" );
        Path base = xdg != null && !xdg.isBlank() ? Path.of( xdg ) : Path.of( System.getProperty( "user.home" ), ".config" );
        return base.resolve( "qonduit" ).resolve( "modules" );
    }

    @SuppressWarnings("unchecked")
    static List<Launcher> load() {
        List<Launcher> list = new ArrayList<>();
        Path dir = directory();
        if (!Files.isDirectory( dir )) return list;
        try (DirectoryStream<Path> files = Files.newDirectoryStream( dir, "*.json" )) {
            List<Path> sorted = new ArrayList<>();
            files.forEach( sorted::add );
            sorted.sort( null );
            for (Path f : sorted) {
                try {
                    Map<String, Object> def = Json.parseObject( Files.readString( f, StandardCharsets.UTF_8 ) );
                    Object name = def.get( "name" );
                    Object cmd = def.get( "command" );
                    if (!(name instanceof String n) || !(cmd instanceof List<?> c) || c.isEmpty()) continue;
                    List<String> command = new ArrayList<>();
                    for (Object o : c) command.add( String.valueOf( o ) );
                    list.add( new Launcher( n, command, def.get( "cwd" ) instanceof String s ? s : null ) );
                } catch (IOException | IllegalArgumentException ex) {
                    System.err.println( "Reading the module definition failed (" + f + "): " + ex.getMessage() );
                }
            }
        } catch (IOException ex) {
            System.err.println( "Reading the module folder failed: " + ex.getMessage() );
        }
        return list;
    }
}
