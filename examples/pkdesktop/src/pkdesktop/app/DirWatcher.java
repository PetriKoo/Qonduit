package pkdesktop.app;

import java.io.IOException;
import java.nio.file.ClosedWatchServiceException;
import java.nio.file.FileSystems;
import java.nio.file.Path;
import java.nio.file.StandardWatchEventKinds;
import java.nio.file.WatchEvent;
import java.nio.file.WatchKey;
import java.nio.file.WatchService;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;

/**
 * Seuraa kansioita (inotify) ja ilmoittaa muuttuneesta kansiosta viiveellä, jotta nopeat peräkkäiset muutokset (esim. latauksen kirjoitus) yhdistyvät yhdeksi ilmoitukseksi.
 * Ilmoitus tulee omalta säikeeltä; käsittelijän pitää synkronoida mallin käyttönsä.
 *
 * @author petri
 */
final class DirWatcher implements AutoCloseable {

    private final WatchService service;
    private final Map<Path, WatchKey> keys = new HashMap<>();
    private final Map<WatchKey, Path> dirs = new HashMap<>();
    private final Set<Path> pending = new LinkedHashSet<>();
    private final Consumer<Path> onChange;
    private final long debounceMillis;
    private final ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor( r -> {
        Thread t = new Thread( r, "dirwatcher-timer" );
        t.setDaemon( true );
        return t;
    } );
    private boolean flushScheduled;
    private volatile boolean closed;

    DirWatcher(Consumer<Path> onChange, long debounceMillis) throws IOException {
        this.onChange = onChange;
        this.debounceMillis = debounceMillis;
        this.service = FileSystems.getDefault().newWatchService();
        Thread t = new Thread( this::loop, "dirwatcher" );
        t.setDaemon( true );
        t.start();
    }

    /** Alkaa seurata kansiota (luonti, poisto ja siirto; {@code modify}: myös sisällön muutokset). Puuttuva kansio ohitetaan. */
    synchronized void watch(Path dir, boolean modify) {
        if (closed || keys.containsKey( dir )) return;
        try {
            WatchKey key = modify
                    ? dir.register( service, StandardWatchEventKinds.ENTRY_CREATE, StandardWatchEventKinds.ENTRY_DELETE, StandardWatchEventKinds.ENTRY_MODIFY )
                    : dir.register( service, StandardWatchEventKinds.ENTRY_CREATE, StandardWatchEventKinds.ENTRY_DELETE );
            keys.put( dir, key );
            dirs.put( key, dir );
        } catch (IOException | RuntimeException ex) {
            // kansiota ei voi seurata (puuttuu tai ei oikeuksia): ei haittaa
        }
    }

    synchronized void unwatch(Path dir) {
        WatchKey key = keys.remove( dir );
        if (key != null) {
            dirs.remove( key );
            key.cancel();
        }
    }

    /** Lopettaa kaikkien seurannan, jonka polku alkaa annetulla (kansio ja sen alikansiot). */
    synchronized void unwatchTree(Path root) {
        for (Path p : new java.util.ArrayList<>( keys.keySet() )) if (p.startsWith( root )) unwatch( p );
    }

    private void loop() {
        while (!closed) {
            WatchKey key;
            try {
                key = service.take();
            } catch (InterruptedException | ClosedWatchServiceException ex) {
                return;
            }
            Path dir;
            synchronized (this) {
                dir = dirs.get( key );
            }
            boolean any = false;
            for (WatchEvent<?> ev : key.pollEvents()) any = true;
            if (!key.reset() && dir != null) unwatch( dir );
            if (dir != null && any) schedule( dir );
        }
    }

    private synchronized void schedule(Path dir) {
        pending.add( dir );
        if (flushScheduled || closed) return;
        flushScheduled = true;
        timer.schedule( this::flush, debounceMillis, TimeUnit.MILLISECONDS );
    }

    private void flush() {
        Set<Path> batch;
        synchronized (this) {
            batch = new LinkedHashSet<>( pending );
            pending.clear();
            flushScheduled = false;
        }
        for (Path p : batch) {
            try {
                onChange.accept( p );
            } catch (RuntimeException ex) {
                System.err.println( "Kansion muutoksen käsittely epäonnistui (" + p + "): " + ex );
            }
        }
    }

    @Override
    public void close() {
        closed = true;
        timer.shutdownNow();
        try {
            service.close();
        } catch (IOException ex) {
            // ei väliä
        }
    }
}
