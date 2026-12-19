package pkhost.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Komponenttien rakennuspalikat ikkunan sisällölle (spec/host-protocol.md luku 3.2).
 *
 * <pre>{@code
 * window.add(Ui.label("Hae:")).add(Ui.textInput("q").placeholder("nimi")).add(Ui.button("go", "Hae"));
 * }</pre>
 *
 * @author petri
 */
public final class Ui {

    private Ui() { }

    /** Yksi komponentti; asetukset ketjutetaan. */
    public static final class Component {
        private final Map<String, Object> map = new LinkedHashMap<>();

        private Component(String type, String id) {
            map.put( "type", type );
            if (id != null) map.put( "id", id );
        }

        public Component set(String key, Object value) { map.put( key, value ); return this; }

        public Component text(String text) { return set( "text", text ); }

        public Component placeholder(String text) { return set( "placeholder", text ); }

        public Component tooltip(String text) { return set( "tooltip", text ); }

        public Component enabled(boolean enabled) { return set( "enabled", enabled ); }

        public Component visible(boolean visible) { return set( "visible", visible ); }

        /** Kuinka suuren osan ylimääräisestä tilasta komponentti saa (0 = ei yhtään). */
        public Component stretch(int stretch) { return set( "stretch", stretch ); }

        public Component readOnly(boolean readOnly) { return set( "read_only", readOnly ); }

        public Component password(boolean password) { return set( "password", password ); }

        /** Lähettää tapahtuman jokaisesta tekstin muutoksesta (muuten vain Enteristä). */
        public Component notifyChanges(boolean notify) { return set( "notify_changes", notify ); }

        public Component checked(boolean checked) { return set( "checked", checked ); }

        public Component selected(Object indexOrText) { return set( "selected", indexOrText ); }

        public Component spacing(int spacing) { return set( "spacing", spacing ); }

        /** Nimetty tyyli (ulkoasu tulee teemasta): clock_big, clock_small, title, subtitle, muted, text, error, welcome, card, field, primary, link, bottom_button. */
        public Component style(String style) { return set( "style", style ); }

        /** Tasaus säiliössä: {@code left}, {@code center} tai {@code right}. */
        public Component align(String align) { return set( "align", align ); }

        /** Tekstin tasaus komponentin sisällä (label, clock): {@code left}, {@code center} tai {@code right}. */
        public Component textAlign(String align) { return set( "text_align", align ); }

        /** Kiinteä leveys pikseleinä. */
        public Component width(int px) { return set( "width", px ); }

        /** Kuvan leveys tekstinä, esim. {@code "20%"} (prosenttia ruudun leveydestä). */
        public Component width(String size) { return set( "width", size ); }

        public Component height(int px) { return set( "height", px ); }

        /** Kuvan korkeus tekstinä, esim. {@code "30%"} (prosenttia ruudun korkeudesta). */
        public Component height(String size) { return set( "height", size ); }

        public Component minHeight(int px) { return set( "min_height", px ); }

        /** Kohdistus tähän komponenttiin, kun näkymä avautuu. */
        public Component autofocus(boolean autofocus) { return set( "autofocus", autofocus ); }

        /** Säiliön reunukset: vasen, ylä, oikea, ala (px). */
        public Component margins(int left, int top, int right, int bottom) { return set( "margins", List.of( left, top, right, bottom ) ); }

        /** Kellon tai päivämäärän muoto (Qt:n muotoilumerkkijono, esim. {@code HH:mm}). */
        public Component format(String format) { return set( "format", format ); }

        /** QML-komponentin alkuarvot ({@code host.data}). */
        public Component data(Map<String, Object> data) { return set( "data", data ); }

        /** QML-komponentin taustaväri (esim. {@code #223344}); oletus ikkunan väri. */
        public Component background(String color) { return set( "background", color ); }

        public Component isDefault(boolean isDefault) { return set( "default", isDefault ); }

        /** Pieni taulukko suoraan viestissä. */
        public Component inline(List<String> columns, List<? extends List<?>> rows) {
            return set( "data_source", inlineSource( columns, rows ) );
        }

        /** Suuri taulukko: SQLite-tiedosto isännän välimuistikansiossa ja SELECT-kysely. */
        public Component sqlite(String file, String query) {
            return set( "data_source", sqliteSource( file, query ) );
        }

        Map<String, Object> toMap() { return map; }
    }

    public static Component label(String text) { return new Component( "label", null ).text( text ); }

    public static Component label(String id, String text) { return new Component( "label", id ).text( text ); }

    public static Component textInput(String id) { return new Component( "text_input", id ); }

    public static Component textArea(String id) { return new Component( "text_area", id ); }

    public static Component button(String id, String text) { return new Component( "button", id ).text( text ); }

    public static Component checkbox(String id, String text) { return new Component( "checkbox", id ).text( text ); }

    public static Component comboBox(String id, String... items) { return new Component( "combo_box", id ).set( "items", List.of( items ) ); }

    public static Component table(String id) { return new Component( "table_view", id ); }

    public static Component spacer() { return new Component( "spacer", null ); }

    /** Kiinteän kokoinen väli (px) asettelussa. */
    public static Component gap(int px) { return new Component( "spacer", null ).set( "size", px ); }

    /** Kello tai päivämäärä, joka päivittyy itse; muoto on Qt:n muotoilumerkkijono. */
    public static Component clock(String format) { return new Component( "clock", null ).format( format ); }

    /** Kuva nimellä (spec-kansio tai välimuistikansion images/); koko pikseleinä tai prosentteina (ks. width/height). */
    /**
     * QML-komponentti (protokolla luku 13): {@code source} on QML-teksti, jota isäntä ajaa rajatussa moottorissa (sallitut importit:
     * QtQuick, QtQuick.Controls, QtQuick.Layouts, QtQuick.Shapes, QtQml, QtQml.Models; ei verkkoa eikä tiedostoja). QML näkee oliot
     * {@code host.data} (moduulin asettamat arvot, sitovat) ja {@code host.send(nimi, arvo)} (tapahtuma moduulille:
     * {@link HostWindow#onQmlEvent}). Alkuarvot: {@link Component#data}.
     */
    public static Component qml(String id, String source) { return new Component( "qml", id ).set( "source", source ); }

    public static Component image(String file) { return new Component( "image", null ).set( "file", file ); }

    public static Component vbox(Component... children) { return container( "vbox", children ); }

    public static Component hbox(Component... children) { return container( "hbox", children ); }

    public static Component group(String title, Component... children) {
        return container( "group", children ).set( "title", title );
    }

    private static Component container(String type, Component[] children) {
        List<Map<String, Object>> list = new ArrayList<>();
        for (Component c : children) list.add( c.toMap() );
        return new Component( type, null ).set( "components", list );
    }

    static Map<String, Object> inlineSource(List<String> columns, List<? extends List<?>> rows) {
        Map<String, Object> ds = new LinkedHashMap<>();
        ds.put( "type", "inline" );
        ds.put( "columns", columns );
        ds.put( "rows", rows );
        return ds;
    }

    static Map<String, Object> sqliteSource(String file, String query) {
        Map<String, Object> ds = new LinkedHashMap<>();
        ds.put( "type", "sqlite" );
        ds.put( "file", file );
        ds.put( "query", query );
        return ds;
    }
}
