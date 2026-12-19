package qonduit.studio;

import java.nio.file.Path;

/** Where Studio keeps its files. Note: HOME is read from the environment, because Java's user.home does not follow it. */
final class Settings {

    private Settings() { }

    static Path dir() {
        String cfg = System.getenv( "XDG_CONFIG_HOME" );
        if (cfg != null && !cfg.isBlank()) return Path.of( cfg, "studio" );
        String home = System.getenv( "HOME" );
        return Path.of( home != null && !home.isBlank() ? home : System.getProperty( "user.home" ), ".config", "studio" );
    }
}
