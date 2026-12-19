package pkdesktop.app;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Tavallisen työpöydän rakennuspalikat: .desktop-tiedostojen luku, suodatus, luokat, Exec-kenttäkoodit, työpöytäkansion haku, tiedostotoiminnot ja roskakori.
 * Aja projektin juuresta: java -cp build/classes:build/test/classes pkdesktop.app.SessionTest
 *
 * @author petri
 */
public class SessionTest {

    private static int failed = 0;

    private static void check(boolean ok, String name) {
        if (!ok) {
            failed++;
            System.out.println( "VIRHE " + name );
        }
    }

    private static void write(Path p, String text) throws Exception {
        Files.createDirectories( p.getParent() );
        Files.writeString( p, text );
    }

    public static void main(String[] args) throws Exception {
        Path tmp = Files.createTempDirectory( "pksession" );
        try {
            entries( tmp );
            exec();
            dirs( tmp );
            files( tmp );
            env();
        } finally {
            FileOps.deleteTree( tmp );
        }
        System.out.println( failed == 0 ? "Kaikki työpöytäympäristön testit läpi" : failed + " virhettä" );
        System.exit( failed == 0 ? 0 : 1 );
    }

    private static void entries(Path tmp) throws Exception {
        Path apps = tmp.resolve( "a/applications" );
        write( apps.resolve( "yksi.desktop" ), "[Desktop Entry]\nType=Application\nName=Yksi\nName[fi]=Ykkönen\nName[fi_FI]=Ykkönen FI\nExec=yksi %F\nIcon=yksi-icon\nCategories=Audio;Player;\nComment=Kommentti\\; puolipiste\n[Desktop Action x]\nName=Toiminto\nExec=muu\n" );
        write( apps.resolve( "alikansio/kaksi.desktop" ), "[Desktop Entry]\nType=Application\nName=Kaksi\nExec=kaksi\nCategories=Game;\n" );
        write( apps.resolve( "piilo.desktop" ), "[Desktop Entry]\nType=Application\nName=Piilo\nExec=x\nNoDisplay=true\n" );
        write( apps.resolve( "poistettu.desktop" ), "[Desktop Entry]\nType=Application\nName=Poistettu\nExec=x\nHidden=true\n" );
        write( apps.resolve( "gnome.desktop" ), "[Desktop Entry]\nType=Application\nName=Gnome\nExec=x\nOnlyShowIn=GNOME;KDE;\n" );
        write( apps.resolve( "ei-kde.desktop" ), "[Desktop Entry]\nType=Application\nName=EiPK\nExec=x\nNotShowIn=PKDesktop;\n" );
        write( apps.resolve( "tryexec.desktop" ), "[Desktop Entry]\nType=Application\nName=Try\nExec=x\nTryExec=/ei/ole/missaan\n" );
        write( apps.resolve( "linkki.desktop" ), "[Desktop Entry]\nType=Link\nName=Linkki\nURL=http://x\n" );
        write( apps.resolve( "ilman-nimea.desktop" ), "[Desktop Entry]\nType=Application\nExec=x\n" );
        write( apps.resolve( "epakelpo.desktop" ), "ei tämä ole desktop-tiedosto" );
        Path other = tmp.resolve( "b/applications" );
        write( other.resolve( "yksi.desktop" ), "[Desktop Entry]\nType=Application\nName=Toinen yksi\nExec=x\n" );
        write( other.resolve( "kolme.desktop" ), "[Desktop Entry]\nType=Application\nName=Kolme\nExec=kolme\n" );

        List<AppEntries.Entry> list = AppEntries.scan( List.of( apps, other, tmp.resolve( "puuttuu" ) ), "PKDesktop", Locale.forLanguageTag( "fi-FI" ) );
        List<String> names = list.stream().map( AppEntries.Entry::name ).sorted().toList();
        check( names.equals( List.of( "Kaksi", "Kolme", "Ykkönen FI" ) ), "näytettävät ohjelmat: " + names );
        AppEntries.Entry one = list.stream().filter( e -> e.id().equals( "yksi.desktop" ) ).findFirst().orElseThrow();
        check( one.comment().equals( "Kommentti; puolipiste" ), "pakomerkit arvossa" );
        check( one.icon().equals( "yksi-icon" ) && one.exec().equals( "yksi %F" ), "kuvake ja Exec (vain Desktop Entry -ryhmä)" );
        check( AppEntries.mainCategory( one ).equals( "AudioVideo" ), "Audio kuuluu luokkaan AudioVideo" );
        check( list.stream().anyMatch( e -> e.id().equals( "alikansio-kaksi.desktop" ) && AppEntries.mainCategory( e ).equals( "Game" ) ), "alikansion tunnus ja luokka" );
        check( list.stream().noneMatch( e -> e.name().equals( "Toinen yksi" ) ), "aiempi kansio peittää saman tunnuksen" );
        AppEntries.Entry fiOnly = AppEntries.parse( apps.resolve( "yksi.desktop" ), "yksi.desktop", Locale.forLanguageTag( "fi" ) );
        check( fiOnly.name().equals( "Ykkönen" ), "kieli ilman maata" );
        check( AppEntries.parse( apps.resolve( "yksi.desktop" ), "yksi.desktop", Locale.ENGLISH ).name().equals( "Yksi" ), "oletusnimi muulla kielellä" );
        check( AppEntries.scan( List.of( apps ), "GNOME", Locale.ENGLISH ).stream().anyMatch( e -> e.name().equals( "Gnome" ) ), "OnlyShowIn täsmää ympäristöön" );

        check( AppEntries.localeFromEnv( Map.of( "LANG", "fi_FI.UTF-8" ) ).equals( Locale.forLanguageTag( "fi-FI" ) ), "LANG fi_FI.UTF-8" );
        check( AppEntries.localeFromEnv( Map.of( "LC_ALL", "de_DE@euro", "LANG", "fi_FI" ) ).getLanguage().equals( "de" ), "LC_ALL ohittaa LANGin" );
        check( AppEntries.localeFromEnv( Map.of( "LANG", "C" ) ).getLanguage().equals( "fi" ), "C-kieli: oletus suomi" );

        Path home = tmp.resolve( "koti" );
        List<Path> dirs = AppEntries.applicationDirs( Map.of( "XDG_DATA_HOME", tmp + "/dh", "XDG_DATA_DIRS", "/x:/y" ), home );
        check( dirs.subList( 0, 3 ).equals( List.of( Path.of( tmp + "/dh/applications" ), Path.of( "/x/applications" ), Path.of( "/y/applications" ) ) ), "ohjelmakansiot: oma ensin" );
        check( AppEntries.applicationDirs( Map.of(), home ).get( 0 ).equals( home.resolve( ".local/share/applications" ) ), "oletuskansio" );

        Path cfg = tmp.resolve( "cfg/autostart" );
        write( cfg.resolve( "a.desktop" ), "[Desktop Entry]\nType=Application\nName=A\nExec=a\nNoDisplay=true\n" );
        write( cfg.resolve( "b.desktop" ), "[Desktop Entry]\nType=Application\nName=B\nExec=b\nHidden=true\n" );
        write( tmp.resolve( "sys/autostart/b.desktop" ), "[Desktop Entry]\nType=Application\nName=B sys\nExec=b\n" );
        write( tmp.resolve( "sys/autostart/c.desktop" ), "[Desktop Entry]\nType=Application\nName=C\nExec=c\nOnlyShowIn=GNOME;\n" );
        write( tmp.resolve( "sys/autostart/d.desktop" ), "[Desktop Entry]\nType=Application\nName=D\nExec=d\n" );
        List<AppEntries.Entry> auto = AppEntries.autostart( Map.of( "XDG_CONFIG_HOME", tmp + "/cfg", "XDG_CONFIG_DIRS", tmp + "/sys" ), home, "PKDesktop", Locale.ENGLISH );
        check( auto.stream().map( AppEntries.Entry::name ).sorted().toList().equals( List.of( "A", "D" ) ), "autostart: NoDisplay käy, Hidden peittää järjestelmän, OnlyShowIn suodattaa: " + auto.stream().map( AppEntries.Entry::name ).toList() );
    }

    private static void exec() {
        check( AppEntries.tokenize( "a  \"b c\" d\\\\e \"f\\\"g\" \"\"" ).equals( List.of( "a", "b c", "d\\e", "f\"g", "" ) ), "Exec jaetaan sanoiksi lainausmerkkien mukaan" );
        AppEntries.Entry e = new AppEntries.Entry( "x.desktop", Path.of( "/tmp/x.desktop" ), "Nimi", "", "", "", "ikoni", List.of(), false, "", false, false, List.of(), List.of(), "", Map.of() );
        java.util.function.Function<String, AppEntries.Entry> with = ex -> new AppEntries.Entry( e.id(), e.file(), e.name(), "", "", ex, e.icon(), List.of(), false, "", false, false, List.of(), List.of(), "", Map.of() );
        check( AppEntries.command( with.apply( "prog %F" ), List.of( "/a", "/b" ) ).equals( List.of( "prog", "/a", "/b" ) ), "%F: kaikki tiedostot" );
        check( AppEntries.command( with.apply( "prog %f" ), List.of( "/a", "/b" ) ).equals( List.of( "prog", "/a" ) ), "%f: yksi tiedosto" );
        check( AppEntries.command( with.apply( "prog %U" ), List.of( "/a b" ) ).equals( List.of( "prog", "file:///a%20b" ) ), "%U: osoitteena" );
        check( AppEntries.command( with.apply( "prog %F" ), List.of() ).equals( List.of( "prog" ) ), "%F ilman tiedostoja katoaa" );
        check( AppEntries.command( with.apply( "prog %i %c 100%%" ), List.of() ).equals( List.of( "prog", "--icon", "ikoni", "Nimi", "100%" ) ), "%i, %c ja %%" );
        check( AppEntries.command( with.apply( "prog --opt=%u %k" ), List.of( "/a" ) ).equals( List.of( "prog", "--opt=", "/tmp/x.desktop" ) ), "kenttäkoodi sanan sisällä: vanhentunut/tuntematon poistuu, %k täsmää" );
    }

    private static void env() {
        Map<String, String> e = SessionModule.launchEnv( Map.of() );
        check( "1".equals( e.get( "_JAVA_AWT_WM_NONREPARENTING" ) ), "käynnistettävien ohjelmien ympäristössä Java-ohjelmien ikkunanhallintavihje" );
        check( "PKDesktop".equals( e.get( "XDG_CURRENT_DESKTOP" ) ), "XDG_CURRENT_DESKTOP" );
    }

    private static void dirs(Path tmp) throws Exception {
        Path home = tmp.resolve( "h" );
        write( home.resolve( ".config/user-dirs.dirs" ), "# kommentti\nXDG_DOWNLOAD_DIR=\"$HOME/Lataukset\"\nXDG_DESKTOP_DIR=\"$HOME/Työpöytä\"\n" );
        check( FolderDesktop.desktopDirOf( Map.of(), home ).equals( home.resolve( "Työpöytä" ) ), "XDG_DESKTOP_DIR luetaan user-dirs.dirs-tiedostosta" );
        write( tmp.resolve( "c2/user-dirs.dirs" ), "XDG_DESKTOP_DIR=\"/data/pöytä\"\n" );
        check( FolderDesktop.desktopDirOf( Map.of( "XDG_CONFIG_HOME", tmp + "/c2" ), home ).equals( Path.of( "/data/pöytä" ) ), "XDG_CONFIG_HOME ja absoluuttinen polku" );
        check( FolderDesktop.desktopDirOf( Map.of( "XDG_CONFIG_HOME", tmp + "/ei" ), home ).equals( home.resolve( "Desktop" ) ), "oletus ~/Desktop" );
    }

    private static void files(Path tmp) throws Exception {
        Path d = tmp.resolve( "f" );
        Files.createDirectories( d );
        check( FileOps.checkName( "ok.txt" ) == null && FileOps.checkName( "" ) != null && FileOps.checkName( "a/b" ) != null && FileOps.checkName( ".." ) != null
                && FileOps.checkName( "x".repeat( 300 ) ) != null, "nimen tarkistus" );
        Path a = FileOps.createFile( d, "a.txt" );
        boolean dup = false;
        try {
            FileOps.createFile( d, "a.txt" );
        } catch (java.io.IOException ex) {
            dup = true;
        }
        check( dup, "olemassa olevaa ei luoda uudelleen" );
        check( FileOps.uniqueTarget( d, "a.txt" ).getFileName().toString().equals( "a (2).txt" ), "vapaa nimi" );
        Path sub = FileOps.createFolder( d, "sub" );
        Path c = FileOps.copy( a, d );
        check( c.getFileName().toString().equals( "a (2).txt" ) && Files.exists( a ), "kopio saa uuden nimen" );
        Path m = FileOps.move( c, sub );
        check( Files.exists( m ) && !Files.exists( c ), "siirto" );
        boolean into = false;
        try {
            FileOps.move( sub, sub );
        } catch (java.io.IOException ex) {
            into = true;
        }
        check( into, "kansiota ei siirretä itsensä sisään" );
        Path r = FileOps.rename( a, "b.txt" );
        check( r.getFileName().toString().equals( "b.txt" ) && Files.exists( r ) && !Files.exists( a ), "nimeäminen" );
        boolean clash = false;
        try {
            FileOps.rename( r, "sub" );
        } catch (java.io.IOException ex) {
            clash = true;
        }
        check( clash, "nimeäminen olemassa olevan päälle estetään" );

        Path dataHome = tmp.resolve( "data" );
        Path t = FileOps.trash( r, dataHome );
        check( Files.exists( t ) && !Files.exists( r ) && t.startsWith( dataHome.resolve( "Trash/files" ) ), "roskakoriin" );
        String info = Files.readString( dataHome.resolve( "Trash/info/b.txt.trashinfo" ) );
        check( info.startsWith( "[Trash Info]\nPath=" + d.toString().replace( " ", "%20" ) + "/b.txt\nDeletionDate=" ), "trashinfo: alkuperäinen polku ja aika: " + info );
        write( d.resolve( "b.txt" ), "toinen" );
        Path t2 = FileOps.trash( d.resolve( "b.txt" ), dataHome );
        check( t2.getFileName().toString().equals( "b (2).txt" ) && Files.exists( dataHome.resolve( "Trash/info/b (2).txt.trashinfo" ) ), "roskakorin nimitörmäys" );
        write( d.resolve( "väli nimi/ä.txt" ), "x" );
        FileOps.trash( d.resolve( "väli nimi" ), dataHome );
        String info3 = Files.readString( dataHome.resolve( "Trash/info/väli nimi.trashinfo" ) );
        check( info3.contains( "Path=" + d.toString() + "/v%C3%A4li%20nimi\n" ), "trashinfon polku koodataan (%20, UTF-8): " + info3 );

        check( FileOps.iconFor( d, true ).equals( "theme:folder" ), "kansion kuvake" );
        check( FileOps.iconFor( Path.of( "x.pdf" ), false ).equals( "theme:application-pdf" ) && FileOps.iconFor( Path.of( "x.ZIP" ), false ).equals( "theme:package-x-generic" ), "pääte määrää kuvakkeen" );
        Path png = d.resolve( "kuva.png" );
        Files.write( png, new byte[] { 1, 2, 3 } );
        check( FileOps.iconFor( png, false ).equals( "path:" + png ), "kuva on oma pienoiskuvansa" );
        check( FileOps.sizeText( 500 ).equals( "500 t" ) && FileOps.sizeText( 2048 ).equals( "2,0 kt" ), "koko tekstinä: " + FileOps.sizeText( 2048 ) );
    }
}
