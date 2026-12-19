package pkdesktop;

import java.nio.file.Files;
import java.nio.file.Path;

/**
 * Käyttäjätunnusten testit: luonti, tarkistus, virheet ja pysyvyys.
 * Aja projektin juuresta: java -cp build/classes pkdesktop.UserStoreTest
 *
 * @author petri
 */
public class UserStoreTest {

    private static int failed = 0;

    private static void check(boolean ok, String name) {
        if (!ok) {
            failed++;
            System.out.println( "VIRHE " + name );
        }
    }

    private static boolean throwsIllegal(Runnable r) {
        try {
            r.run();
            return false;
        } catch (IllegalArgumentException ex) {
            return true;
        }
    }

    public static void main(String[] args) throws Exception {
        Path base = Files.createTempDirectory( "pkdesktop-users" );
        UserStore store = new UserStore( base );
        check( store.isEmpty(), "aluksi tyhjä" );
        check( store.verify( "ei-ole", "salasana1".toCharArray() ) == null, "tuntematon tunnus hylätään" );

        check( store.create( "Petri", "salasana1".toCharArray() ).equals( "Petri" ), "luonti palauttaa nimen" );
        check( store.verify( "Petri", "salasana1".toCharArray() ).equals( "Petri" ), "oikea salasana hyväksytään" );
        check( store.verify( "petri", "salasana1".toCharArray() ).equals( "Petri" ), "tunnus ei erottele kokoa, palauttaa tallennetun nimen" );
        check( store.verify( "Petri", "salasana2".toCharArray() ) == null, "väärä salasana hylätään" );
        check( store.verify( "Petri", "".toCharArray() ) == null, "tyhjä salasana hylätään" );

        check( throwsIllegal( () -> store.create( "PETRI", "toinensalasana".toCharArray() ) ), "kaksoistunnus (eri kirjainkoko) hylätään" );
        check( throwsIllegal( () -> store.create( "../paha", "salasana1".toCharArray() ) ), "polkua yrittävä tunnus hylätään" );
        check( throwsIllegal( () -> store.create( "lyhyt", "12345".toCharArray() ) ), "liian lyhyt salasana hylätään" );
        check( store.names().equals( java.util.List.of( "Petri" ) ), "epäonnistuneet luonnit eivät jätä jälkiä" );

        // Pysyvyys: uusi esiintymä lukee saman tiedoston
        store.setLastUser( "Petri" );
        UserStore again = new UserStore( base );
        check( again.verify( "Petri", "salasana1".toCharArray() ) != null, "tunnus säilyy levyllä" );
        check( again.getLastUser().equals( "Petri" ), "viimeisin käyttäjä säilyy" );

        // Salasanaa ei saa löytyä tiedostosta selkotekstinä
        String file = Files.readString( base.resolve( "users.xml" ) );
        check( !file.contains( "salasana1" ), "salasanaa ei tallenneta selkotekstinä" );

        // Työpöytätiedosto on käyttäjäkohtainen
        check( again.desktopFile( "Petri" ).startsWith( base.resolve( "users" ) ), "työpöytätiedosto käyttäjän omassa kansiossa" );

        System.out.println( failed == 0 ? "Kaikki käyttäjätestit läpi" : failed + " testiä epäonnistui" );
        if (failed > 0) System.exit( 1 );
    }
}
