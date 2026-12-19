package qonduit.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Pieni JSON-jäsennin ja -kirjoitin (JDK:ssa ei ole omaa). Tyypit: Map, List, String, Long, Double, Boolean, null.
 *
 * @author petri
 */
public final class Json {

    private Json() { }

    public static Object parse(String text) {
        Parser p = new Parser( text );
        Object value = p.value();
        p.skipSpace();
        if (p.pos != text.length()) throw p.error( "odottamaton merkki" );
        return value;
    }

    /** Jäsentää objektin (muuten IllegalArgumentException). */
    @SuppressWarnings("unchecked")
    public static Map<String, Object> parseObject(String text) {
        Object o = parse( text );
        if (!(o instanceof Map)) throw new IllegalArgumentException( "JSON-objekti odotettiin" );
        return (Map<String, Object>) o;
    }

    public static String write(Object value) {
        StringBuilder sb = new StringBuilder();
        write( sb, value );
        return sb.toString();
    }

    private static void write(StringBuilder sb, Object v) {
        switch (v) {
            case null -> sb.append( "null" );
            case String s -> writeString( sb, s );
            case Boolean b -> sb.append( b );
            case Double d -> {
                if (d.isNaN() || d.isInfinite()) throw new IllegalArgumentException( "Luku ei kelpaa JSONiin: " + d );
                sb.append( d );
            }
            case Number n -> sb.append( n );
            case Map<?, ?> m -> {
                sb.append( '{' );
                boolean first = true;
                for (Map.Entry<?, ?> e : m.entrySet()) {
                    if (!first) sb.append( ',' );
                    first = false;
                    writeString( sb, String.valueOf( e.getKey() ) );
                    sb.append( ':' );
                    write( sb, e.getValue() );
                }
                sb.append( '}' );
            }
            case Iterable<?> it -> {
                sb.append( '[' );
                boolean first = true;
                for (Object o : it) {
                    if (!first) sb.append( ',' );
                    first = false;
                    write( sb, o );
                }
                sb.append( ']' );
            }
            case Object[] arr -> write( sb, java.util.Arrays.asList( arr ) );
            default -> throw new IllegalArgumentException( "Tuntematon JSON-tyyppi: " + v.getClass() );
        }
    }

    private static void writeString(StringBuilder sb, String s) {
        sb.append( '"' );
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt( i );
            switch (c) {
                case '"' -> sb.append( "\\\"" );
                case '\\' -> sb.append( "\\\\" );
                case '\n' -> sb.append( "\\n" );
                case '\r' -> sb.append( "\\r" );
                case '\t' -> sb.append( "\\t" );
                default -> {
                    if (c < 0x20) sb.append( String.format( "\\u%04x", (int) c ) );
                    else sb.append( c );
                }
            }
        }
        sb.append( '"' );
    }

    private static final class Parser {
        final String s;
        int pos;

        Parser(String s) { this.s = s; }

        IllegalArgumentException error(String msg) {
            return new IllegalArgumentException( "JSON-virhe kohdassa " + pos + ": " + msg );
        }

        void skipSpace() {
            while (pos < s.length() && Character.isWhitespace( s.charAt( pos ) )) pos++;
        }

        Object value() {
            skipSpace();
            if (pos >= s.length()) throw error( "odotettiin arvoa" );
            char c = s.charAt( pos );
            if (c == '{') return object();
            if (c == '[') return array();
            if (c == '"') return string();
            if (s.startsWith( "true", pos )) { pos += 4; return Boolean.TRUE; }
            if (s.startsWith( "false", pos )) { pos += 5; return Boolean.FALSE; }
            if (s.startsWith( "null", pos )) { pos += 4; return null; }
            return number();
        }

        Map<String, Object> object() {
            Map<String, Object> m = new LinkedHashMap<>();
            pos++;
            skipSpace();
            if (peek( '}' )) { pos++; return m; }
            while (true) {
                skipSpace();
                if (pos >= s.length() || s.charAt( pos ) != '"') throw error( "odotettiin avainta" );
                String key = string();
                skipSpace();
                if (!peek( ':' )) throw error( "odotettiin :" );
                pos++;
                m.put( key, value() );
                skipSpace();
                if (peek( ',' )) { pos++; continue; }
                if (peek( '}' )) { pos++; return m; }
                throw error( "odotettiin , tai }" );
            }
        }

        List<Object> array() {
            List<Object> list = new ArrayList<>();
            pos++;
            skipSpace();
            if (peek( ']' )) { pos++; return list; }
            while (true) {
                list.add( value() );
                skipSpace();
                if (peek( ',' )) { pos++; continue; }
                if (peek( ']' )) { pos++; return list; }
                throw error( "odotettiin , tai ]" );
            }
        }

        boolean peek(char c) { return pos < s.length() && s.charAt( pos ) == c; }

        String string() {
            StringBuilder sb = new StringBuilder();
            pos++;   // aloittava "
            while (pos < s.length()) {
                char c = s.charAt( pos++ );
                if (c == '"') return sb.toString();
                if (c != '\\') { sb.append( c ); continue; }
                if (pos >= s.length()) break;
                char e = s.charAt( pos++ );
                switch (e) {
                    case '"', '\\', '/' -> sb.append( e );
                    case 'b' -> sb.append( '\b' );
                    case 'f' -> sb.append( '\f' );
                    case 'n' -> sb.append( '\n' );
                    case 'r' -> sb.append( '\r' );
                    case 't' -> sb.append( '\t' );
                    case 'u' -> {
                        if (pos + 4 > s.length()) throw error( "keskeneräinen \\u" );
                        sb.append( (char) Integer.parseInt( s.substring( pos, pos + 4 ), 16 ) );
                        pos += 4;
                    }
                    default -> throw error( "tuntematon escape \\" + e );
                }
            }
            throw error( "merkkijono ei pääty" );
        }

        Object number() {
            int start = pos;
            while (pos < s.length() && "+-0123456789.eE".indexOf( s.charAt( pos ) ) >= 0) pos++;
            String t = s.substring( start, pos );
            if (t.isEmpty()) throw error( "odotettiin arvoa" );
            try {
                if (t.indexOf( '.' ) < 0 && t.indexOf( 'e' ) < 0 && t.indexOf( 'E' ) < 0) return Long.parseLong( t );
                return Double.parseDouble( t );
            } catch (NumberFormatException ex) {
                throw error( "virheellinen luku '" + t + "'" );
            }
        }
    }
}
