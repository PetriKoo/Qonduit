#include "Server.h"
#include "Shell.h"
#include "IconRef.h"
#include "WindowFrame.h"
#include "WindowManager.h"

#include <QApplication>
#include <QCommandLineParser>
#include <QDir>
#include <QFileInfo>
#include <QMessageBox>
#include <QQuickWindow>
#include <QScreen>
#include <QSocketNotifier>
#include <QStandardPaths>
#include <QTextStream>
#include <csignal>
#include <execinfo.h>
#include <sys/socket.h>
#include <unistd.h>

// Etsii määrittelykansion (spec/): valinta, ympäristömuuttuja, sitten ylöspäin ohjelman sijainnista
static QString findSpecDir(const QString& option) {
    QStringList candidates;
    if (!option.isEmpty()) candidates << option;
    if (qEnvironmentVariableIsSet("QONDUIT_SPEC")) candidates << qEnvironmentVariable("QONDUIT_SPEC");
    QDir d(QCoreApplication::applicationDirPath());
    for (int i = 0; i < 6; ++i, d.cdUp()) candidates << d.filePath("spec");
    candidates << QDir::current().filePath("spec");
    for (const QString& c : std::as_const(candidates)) {
        if (QFileInfo::exists(c + "/logo.png")) return QDir(c).absolutePath();
    }
    return QString();
}

// Kaatumisen jälki lokiin (stderr; istunnossa ~/.cache/pkdesktop/session.log): signaali ja pinon jäljet, sitten tavallinen kaatuminen
static void onCrash(int sig) {
    static const char head[] = "\n*** Qonduit kaatui, signaali ";
    const ssize_t a = ::write(2, head, sizeof(head) - 1);
    char num[8] = {char('0' + (sig / 10) % 10), char('0' + sig % 10), '\n', 0};
    const ssize_t b = ::write(2, num, 3);
    (void)a; (void)b;
    void* frames[64];
    const int n = backtrace(frames, 64);
    backtrace_symbols_fd(frames, n, 2);
    ::signal(sig, SIG_DFL);
    ::raise(sig);
}

// Signaalit käsitellään itsekutsun (self-pipe) kautta, jotta Qt:n koodia ei ajeta signaalikäsittelijässä
static int g_signalFd[2] = {-1, -1};

static void onSignal(int) {
    const char byte = 1;
    const ssize_t ignored = ::write(g_signalFd[0], &byte, 1);
    (void)ignored;
}

int main(int argc, char** argv) {
    for (int sig : {SIGSEGV, SIGABRT, SIGBUS, SIGFPE, SIGILL}) ::signal(sig, onCrash);
    // QML-komponentit (protokolla luku 13): ohjelmistopiirto toimii kaikkialla (Xephyr, ilman GL:ää, offscreen); QONDUIT_QML_GL=1 käyttää
    // Qt:n oletusta (GPU). Controls-tyyli on Basic, jotta ulkoasu on sama kaikissa ympäristöissä.
    if (!qEnvironmentVariableIsSet("QONDUIT_QML_GL")) QQuickWindow::setGraphicsApi(QSGRendererInterface::Software);
    if (!qEnvironmentVariableIsSet("QT_QUICK_CONTROLS_STYLE")) qputenv("QT_QUICK_CONTROLS_STYLE", "Basic");
    QApplication app(argc, argv);
    QApplication::setApplicationName("qonduit-host");
    QApplication::setApplicationVersion(QONDUIT_VERSION);
    QApplication::setStyle("Fusion");
    IconRef::initTheme();   // kuvaketeema (theme:-kuvakkeet)   // sama ulkoasu kaikissa ympäristöissä

    QCommandLineParser parser;
    parser.setApplicationDescription("Qonduit - työpöytäisäntä Java- ja muille moduuleille");
    parser.addHelpOption();
    parser.addVersionOption();
    QCommandLineOption windowed("windowed", "Avaa tavalliseen ikkunaan kokoruudun sijaan.");
    QCommandLineOption noSplash("no-splash", "Ohita aloitusruutu.");
    QCommandLineOption debug("allow-debug", "Salli testauskomennot (vain testikäyttöön).");
    QCommandLineOption noWm("no-wm", "Älä ryhdy X11-ikkunanhallitsijaksi.");
    QCommandLineOption noTray("no-tray", "Älä ryhdy ilmoitusalueen (StatusNotifier) isännäksi.");
    QCommandLineOption monitorsOpt("monitors", "Näytöt käsin: \"x,y,LxK;x,y,LxK\" (työpöytäalueen koordinaatit); oletuksena Qt:n näytöt.", "list");
    QCommandLineOption specOpt("spec-dir", "Määrittelykansio (spec/).", "dir");
    parser.addOptions({windowed, noSplash, debug, noWm, noTray, monitorsOpt, specOpt});
    parser.process(app);

    const QString runtime = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation) + "/qonduit";
    const QString socketPath = runtime + "/qonduit.sock";
    const QString cacheDir = runtime + "/cache";

    Shell shell(socketPath, findSpecDir(parser.value(specOpt)), cacheDir, !parser.isSet(noSplash));
    Server server(&shell, socketPath, cacheDir, parser.isSet(debug));
    if (!parser.isSet(noTray) && qEnvironmentVariable("QONDUIT_TRAY") != "0") shell.startTray();
    QString error;
    if (!server.start(&error)) {
        QTextStream(stderr) << "qonduit-host: " << error << "\n";
        return 1;
    }
    QObject::connect(&shell, &Shell::shutdownConfirmed, &app, [&] {
        shell.allowClose();
        server.notifyShutdown();
        QApplication::quit();
    });

    // SIGTERM/SIGINT/SIGHUP: sammutus ilman varmistusta; moduulit saavat shutdown-tapahtuman ja socket siivotaan
    if (::socketpair(AF_UNIX, SOCK_STREAM, 0, g_signalFd) == 0) {
        auto* notifier = new QSocketNotifier(g_signalFd[1], QSocketNotifier::Read, &app);
        QObject::connect(notifier, &QSocketNotifier::activated, &app, [&] {
            char buf[16];
            const ssize_t ignored = ::read(g_signalFd[1], buf, sizeof buf);
            (void)ignored;
            shell.allowClose();
            server.notifyShutdown();
            QApplication::quit();
        });
        struct sigaction sa {};
        sa.sa_handler = onSignal;
        sigemptyset(&sa.sa_mask);
        for (int sig : {SIGTERM, SIGINT, SIGHUP}) sigaction(sig, &sa, nullptr);
    }

    // Näytöt: --monitors-valinta (käsin, esim. kun Qt ei näe niitä) tai Qt:n näytöt. Usealla näytöllä kuori peittää koko työpöydän (kaikkien näyttöjen yhdiste)
    QList<QRect> overrideMonitors;
    for (const QString& part : parser.value(monitorsOpt).split(';', Qt::SkipEmptyParts)) {
        const QStringList xy = part.split(',');
        if (xy.size() != 3) continue;
        const QStringList wh = xy[2].split('x');
        if (wh.size() != 2) continue;
        overrideMonitors << QRect(xy[0].toInt(), xy[1].toInt(), wh[0].toInt(), wh[1].toInt());
    }
    setHostMonitors(overrideMonitors);
    const bool multiScreen = overrideMonitors.isEmpty() && QGuiApplication::screens().size() > 1;
    if (multiScreen && !parser.isSet(windowed)) {
        QRect all;
        for (QScreen* sc : QGuiApplication::screens()) all = all.united(sc->geometry());
        shell.setWindowFlag(Qt::FramelessWindowHint);
        shell.setGeometry(all);
        shell.setSpanMonitors(true);
        shell.show();
    } else if (parser.isSet(windowed)) {
        QSize size(1280, 800);
        if (!overrideMonitors.isEmpty()) {   // käsin annetut näytöt (testit): ikkuna peittää niiden yhdisteen
            QRect all;
            for (const QRect& r : std::as_const(overrideMonitors)) all = all.united(r);
            size = QSize(all.right() + 1, all.bottom() + 1);
        }
        shell.resize(size);
        shell.show();
    } else {
        shell.showFullScreen();
        // Ilman ikkunointiohjelmaa (oma X-istunto) täyden ruudun tila ei toteudu itsestään: asetetaan koko itse
        if (QScreen* screen = shell.screen()) shell.setGeometry(screen->geometry());
    }
    shell.start();
    shell.applyMonitors();   // usealla näytöllä jokaisella oma työpöytä; tehtäväpalkki päänäytölle
    shell.prewarm();   // kehys ja Käynnistä-valikko muistiin ennen kuin ensimmäinen ohjelma ehtii pyytää ikkunaa

    // Ikkunanhallinta alkaa vasta, kun kuori on näkyvissä. Jos toinen hallitsija on käynnissä (tai ympäristö ei ole X11),
    // Qonduit toimii kuten ennen: vain omat ikkunat.
    WindowManager wm(&shell);
    if (!parser.isSet(noWm)) {
        QString reason;
        if (wm.start(&reason)) shell.setWindowManager(&wm);
        else if (reason != "ei X11-ympäristö") QTextStream(stdout) << "qonduit-host: ikkunanhallinta ei käytössä (" << reason << ")\n";
    }
    QTextStream(stdout) << "qonduit-host kuuntelee: " << socketPath << "\n" << Qt::flush;
    const int rc = app.exec();
    // WindowManager tuhoutuu ennen palvelinta: yhteyksien purku ei saa enää kutsua sitä (käyttö tuhoutuneeseen olioon kaatoi isännän sammutuksessa)
    shell.setWindowManager(nullptr);
    return rc;
}
