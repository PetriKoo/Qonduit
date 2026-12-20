package pkdesktop;

import java.nio.file.Files;
import java.nio.file.Path;

/**
 * User account tests: creation, checking, errors and persistence.
 * Run from the project's root: java -cp build/classes pkdesktop.UserStoreTest
 *
 * @author petri
 */
public class UserStoreTest {

    private static int failed = 0;

    private static void check(boolean ok, String name) {
        if (!ok) {
            failed++;
            System.out.println( "FAIL " + name );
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
        check( store.isEmpty(), "empty at first" );
        check( store.verify( "ei-ole", "salasana1".toCharArray() ) == null, "an unknown user is rejected" );

        check( store.create( "Petri", "salasana1".toCharArray() ).equals( "Petri" ), "creation returns the name" );
        check( store.verify( "Petri", "salasana1".toCharArray() ).equals( "Petri" ), "the right password is accepted" );
        check( store.verify( "petri", "salasana1".toCharArray() ).equals( "Petri" ), "the user name is case-insensitive and returns the stored name" );
        check( store.verify( "Petri", "salasana2".toCharArray() ) == null, "a wrong password is rejected" );
        check( store.verify( "Petri", "".toCharArray() ) == null, "an empty password is rejected" );

        check( throwsIllegal( () -> store.create( "PETRI", "toinensalasana".toCharArray() ) ), "a duplicate user (different case) is rejected" );
        check( throwsIllegal( () -> store.create( "../paha", "salasana1".toCharArray() ) ), "a user name trying a path is rejected" );
        check( throwsIllegal( () -> store.create( "lyhyt", "12345".toCharArray() ) ), "too short a password is rejected" );
        check( store.names().equals( java.util.List.of( "Petri" ) ), "failed creations leave no traces" );

        // Persistence: a new instance reads the same file
        store.setLastUser( "Petri" );
        UserStore again = new UserStore( base );
        check( again.verify( "Petri", "salasana1".toCharArray() ) != null, "the user stays on the disk" );
        check( again.getLastUser().equals( "Petri" ), "the last user stays" );

        // The password must not be found in the file as plain text
        String file = Files.readString( base.resolve( "users.xml" ) );
        check( !file.contains( "salasana1" ), "the password is not stored as plain text" );

        // The desktop file is per user
        check( again.desktopFile( "Petri" ).startsWith( base.resolve( "users" ) ), "the desktop file is in the user's own folder" );

        System.out.println( failed == 0 ? "All user tests passed" : failed + " failed" );
        if (failed > 0) System.exit( 1 );
    }
}
