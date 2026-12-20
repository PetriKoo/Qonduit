package qonduit.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Building blocks for the components of a window's contents (protocol.md chapter 3.2).
 *
 * <pre>{@code
 * window.add(Ui.label("Search:")).add(Ui.textInput("q").placeholder("name")).add(Ui.button("go", "Search"));
 * }</pre>
 *
 * @author petri
 */
public final class Ui {

    private Ui() { }

    /** One component; the settings are chained. */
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

        /** How large a share of the extra space the component gets (0 = none). */
        public Component stretch(int stretch) { return set( "stretch", stretch ); }

        public Component readOnly(boolean readOnly) { return set( "read_only", readOnly ); }

        public Component password(boolean password) { return set( "password", password ); }

        /** Sends an event on every change of the text (otherwise only on Enter). */
        public Component notifyChanges(boolean notify) { return set( "notify_changes", notify ); }

        public Component checked(boolean checked) { return set( "checked", checked ); }

        public Component selected(Object indexOrText) { return set( "selected", indexOrText ); }

        public Component spacing(int spacing) { return set( "spacing", spacing ); }

        /** A named style (the look comes from the theme): clock_big, clock_small, title, subtitle, muted, text, error, welcome, card, field, primary, link, bottom_button. */
        public Component style(String style) { return set( "style", style ); }

        /** Alignment in the container: {@code left}, {@code center} or {@code right}. */
        public Component align(String align) { return set( "align", align ); }

        /** Alignment of the text inside the component (label, clock): {@code left}, {@code center} or {@code right}. */
        public Component textAlign(String align) { return set( "text_align", align ); }

        /** A fixed width in pixels. */
        public Component width(int px) { return set( "width", px ); }

        /** An image's width as text, e.g. {@code "20%"} (percent of the screen width). */
        public Component width(String size) { return set( "width", size ); }

        public Component height(int px) { return set( "height", px ); }

        /** An image's height as text, e.g. {@code "30%"} (percent of the screen height). */
        public Component height(String size) { return set( "height", size ); }

        public Component minHeight(int px) { return set( "min_height", px ); }

        /** Focus this component when the view opens. */
        public Component autofocus(boolean autofocus) { return set( "autofocus", autofocus ); }

        /** The container's margins: left, top, right, bottom (px). */
        public Component margins(int left, int top, int right, int bottom) { return set( "margins", List.of( left, top, right, bottom ) ); }

        /** The format of a clock or a date (a Qt format string, e.g. {@code HH:mm}). */
        public Component format(String format) { return set( "format", format ); }

        /** The initial values of a QML component ({@code host.data}). */
        public Component data(Map<String, Object> data) { return set( "data", data ); }

        /** The background color of a QML component (e.g. {@code #223344}); default the window's color. */
        public Component background(String color) { return set( "background", color ); }

        public Component isDefault(boolean isDefault) { return set( "default", isDefault ); }

        /** A small table directly in the message. */
        public Component inline(List<String> columns, List<? extends List<?>> rows) {
            return set( "data_source", inlineSource( columns, rows ) );
        }

        /** A large table: an SQLite file in the host's cache directory and a SELECT query. */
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

    /** A fixed-size gap (px) in the layout. */
    public static Component gap(int px) { return new Component( "spacer", null ).set( "size", px ); }

    /** A clock or a date that updates itself; the format is a Qt format string. */
    public static Component clock(String format) { return new Component( "clock", null ).format( format ); }

    /** An image by name (the spec directory or the cache directory's images/); size in pixels or percent (see width/height). */
    /**
     * A QML component (protocol chapter 13): {@code source} is QML text that the host runs in a restricted engine (allowed imports:
     * QtQuick, QtQuick.Controls, QtQuick.Layouts, QtQuick.Shapes, QtQml, QtQml.Models; no network and no files). The QML sees the objects
     * {@code host.data} (values set by the module, bindable) and {@code host.send(name, value)} (an event for the module:
     * {@link HostWindow#onQmlEvent}). Initial values: {@link Component#data}.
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
