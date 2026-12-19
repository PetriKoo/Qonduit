package pkdesktop.app;

import java.util.List;
import java.util.function.Consumer;
import pkdesktop.DesktopContainer;
import pkdesktop.DesktopItem;
import pkdesktop.DropPrompts;

/**
 * Ajaa tyypin pudotuskysymykset (types.xml &lt;on-drop&gt;, SPEC.md 4.4) isännän kysymysruuduilla.
 * Kysymykset esitetään vuorotellen; virheellinen vastaus näyttää virheen ja kysyy uudelleen,
 * peruutus peruu koko lisäyksen (jo hyväksytyt aiemmat vastaukset saavat jäädä).
 *
 * @author petri
 */
final class DropRunner {

    private DropRunner() { }

    /** Ajaa kysymykset; {@code done} saa true, jos kaikkiin vastattiin, false jos käyttäjä perui. */
    static void run(Dialogs dialogs, DesktopContainer container, DesktopItem item, List<DropPrompts.Ask> asks,
                    Consumer<Boolean> done) {
        step( dialogs, container, item, asks, 0, done );
    }

    private static void step(Dialogs dialogs, DesktopContainer container, DesktopItem item, List<DropPrompts.Ask> asks,
                             int index, Consumer<Boolean> done) {
        if (index >= asks.size()) {
            done.accept( true );
            return;
        }
        DropPrompts.Ask ask = asks.get( index );
        ask( dialogs, ask, container, item, DropPrompts.initialValue( ask, item ), answer -> {
            if (answer == null) {
                done.accept( false );
                return;
            }
            DropPrompts.storeAnswer( ask, item, answer );
            step( dialogs, container, item, asks, index + 1, done );
        } );
    }

    // result saa hyväksytyn vastauksen tai null, jos käyttäjä perui
    private static void ask(Dialogs dialogs, DropPrompts.Ask ask, DesktopContainer container, DesktopItem item,
                            String initial, Consumer<String> result) {
        dialogs.prompt( ask.field(), DropPrompts.questionText( ask, container, item ), initial, answer -> {
            if (answer == null) {
                result.accept( null );
            } else if (DropPrompts.isValidAnswer( ask, answer )) {
                result.accept( answer );
            } else {
                dialogs.message( ask.field(), ask.error(), "warning", List.of( "ok" ),
                        button -> ask( dialogs, ask, container, item, answer, result ) );
            }
        } );
    }
}
