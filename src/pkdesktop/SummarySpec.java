package pkdesktop;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.w3c.dom.Element;

/**
 * Säiliön yhteenveto, joka on määritelty types.xml:ssä (SPEC.md 4.3).
 *
 * @author petri
 */
public final class SummarySpec {

    private record Factor(String field, BigDecimal defaultValue) { }

    private record Value(String name, boolean sum, List<Factor> factors, String format) { }

    private static final Pattern PLACEHOLDER = Pattern.compile( "\\{([^{}]+)\\}" );

    private final String template;
    private final String incompleteNote;
    private final String ofType;
    private final List<Value> values = new ArrayList<>();

    private SummarySpec(Element el) {
        template = el.getAttribute( "template" );
        incompleteNote = el.getAttribute( "incomplete" );
        ofType = el.getAttribute( "of-type" );
        for (Element v : TypeLoader.children( el, "value" )) {
            String name = v.getAttribute( "name" );
            String op = v.getAttribute( "op" );
            String format = v.hasAttribute( "format" ) ? v.getAttribute( "format" ) : "number";
            if (!format.equals( "number" ) && !format.equals( "money" )) {
                throw new IllegalArgumentException( "Tuntematon format: " + format );
            }
            switch (op) {
                case "count" -> values.add( new Value( name, false, List.of(), format ) );
                case "sum" -> values.add( new Value( name, true, parseFactors( v.getAttribute( "of" ) ), format ) );
                default -> throw new IllegalArgumentException( "Tuntematon op: " + op );
            }
        }
        // Tuntemattomat paikanvaraajat ovat virhe jo määrityksiä luettaessa
        Matcher m = PLACEHOLDER.matcher( template );
        while (m.find()) {
            String name = m.group( 1 );
            if (!name.equals( "incomplete" ) && values.stream().noneMatch( x -> x.name().equals( name ) )) {
                throw new IllegalArgumentException( "Tuntematon paikanvaraaja yhteenvedossa: {" + name + "}" );
            }
        }
    }

    public static SummarySpec parse(Element el) { return new SummarySpec( el ); }

    /** Kentät, joihin yhteenveto viittaa (tekijät). */
    public java.util.Set<String> fieldNames() {
        java.util.Set<String> names = new java.util.LinkedHashSet<>();
        for (Value v : values) for (Factor f : v.factors()) names.add( f.field() );
        return names;
    }

    private static List<Factor> parseFactors(String of) {
        if (of.isBlank()) throw new IllegalArgumentException( "sum vaatii of-attribuutin" );
        List<Factor> factors = new ArrayList<>();
        for (String part : of.split( "\\*" )) {
            int q = part.indexOf( '?' );
            String field = (q < 0 ? part : part.substring( 0, q )).trim();
            BigDecimal def = null;
            if (q >= 0) {
                def = Numbers.parse( part.substring( q + 1 ) );
                if (def == null) throw new IllegalArgumentException( "Virheellinen oletusarvo: " + part );
            }
            factors.add( new Factor( field, def ) );
        }
        return factors;
    }

    public String evaluate(DesktopContainer container) {
        Map<String, BigDecimal> sums = new LinkedHashMap<>();
        Map<String, Integer> counts = new LinkedHashMap<>();
        int incomplete = 0;

        for (DesktopItem row : container.getChildren()) {
            if (!ofType.isEmpty() && !row.getType().getId().equals( ofType )) continue;

            Map<String, BigDecimal> products = new LinkedHashMap<>();
            boolean complete = true;
            for (Value v : values) {
                if (!v.sum()) continue;
                BigDecimal product = BigDecimal.ONE;
                for (Factor f : v.factors()) {
                    BigDecimal x = factorValue( row, f );
                    if (x == null) { complete = false; break; }
                    product = product.multiply( x );
                }
                if (!complete) break;
                products.put( v.name(), product );
            }
            // Epätäydellinen rivi jätetään pois kaikista arvoista
            if (!complete) { incomplete++; continue; }
            for (Value v : values) {
                if (v.sum()) sums.merge( v.name(), products.get( v.name() ), BigDecimal::add );
                else counts.merge( v.name(), 1, Integer::sum );
            }
        }

        Matcher m = PLACEHOLDER.matcher( template );
        StringBuilder out = new StringBuilder();
        while (m.find()) {
            String name = m.group( 1 );
            String text;
            if (name.equals( "incomplete" )) {
                text = incomplete > 0 ? incompleteNote.replace( "{n}", String.valueOf( incomplete ) ) : "";
            } else {
                Value v = values.stream().filter( x -> x.name().equals( name ) ).findFirst().orElseThrow();
                BigDecimal result = v.sum() ? sums.getOrDefault( name, BigDecimal.ZERO )
                                            : BigDecimal.valueOf( counts.getOrDefault( name, 0 ) );
                text = Numbers.format( result, v.format() );
            }
            m.appendReplacement( out, Matcher.quoteReplacement( text ) );
        }
        m.appendTail( out );
        return out.toString();
    }

    // Kentän arvo luvuksi; puuttuva tai tyhjä kenttä antaa oletuksen, virheellinen arvo null
    private static BigDecimal factorValue(DesktopItem row, Factor f) {
        String text = row.getProperties().get( f.field() );
        if (text == null || text.isBlank()) return f.defaultValue();
        return Numbers.parse( text );
    }
}
