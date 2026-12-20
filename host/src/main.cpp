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

// Finds the spec folder (spec/): the option, the environment variable, then upwards from the program's location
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

// A crash trace into the log (stderr; in a session ~/.cache/pkdesktop/session.log): the signal and the stack trace, then an ordinary crash
static void onCrash(int sig) {
    static const char head[] = "\n*** Qonduit crashed, signal ";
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

// Signals are handled through a self-pipe, so Qt's code is not run in a signal handler
static int g_signalFd[2] = {-1, -1};

static void onSignal(int) {
    const char byte = 1;
    const ssize_t ignored = ::write(g_signalFd[0], &byte, 1);
    (void)ignored;
}

int main(int argc, char** argv) {
    for (int sig : {SIGSEGV, SIGABRT, SIGBUS, SIGFPE, SIGILL}) ::signal(sig, onCrash);
    // QML components (protocol chapter 13): software rendering works everywhere (Xephyr, without GL, offscreen); QONDUIT_QML_GL=1 uses
    // Qt's default (GPU). The Controls style is Basic, so the look is the same in every environment.
    if (!qEnvironmentVariableIsSet("QONDUIT_QML_GL")) QQuickWindow::setGraphicsApi(QSGRendererInterface::Software);
    if (!qEnvironmentVariableIsSet("QT_QUICK_CONTROLS_STYLE")) qputenv("QT_QUICK_CONTROLS_STYLE", "Basic");
    QApplication app(argc, argv);
    QApplication::setApplicationName("qonduit-host");
    QApplication::setApplicationVersion(QONDUIT_VERSION);
    QApplication::setStyle("Fusion");
    IconRef::initTheme();   // the icon theme (theme: icons)   // the same look in every environment

    QCommandLineParser parser;
    parser.setApplicationDescription("Qonduit - a desktop host for Java and other modules");
    parser.addHelpOption();
    parser.addVersionOption();
    QCommandLineOption windowed("windowed", "Open in an ordinary window instead of full screen.");
    QCommandLineOption noSplash("no-splash", "Skip the splash screen.");
    QCommandLineOption debug("allow-debug", "Allow test commands (for testing only).");
    QCommandLineOption noWm("no-wm", "Do not become the X11 window manager.");
    QCommandLineOption noTray("no-tray", "Do not become the notification area (StatusNotifier) host.");
    QCommandLineOption monitorsOpt("monitors", "Displays by hand: \"x,y,WxH;x,y,WxH\" (desktop area coordinates); by default Qt's displays.", "list");
    QCommandLineOption specOpt("spec-dir", "The resource folder (spec/).", "dir");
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

    // SIGTERM/SIGINT/SIGHUP: shutdown without confirmation; the modules get the shutdown event and the socket is cleaned up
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

    // Displays: the --monitors option (by hand, e.g. when Qt does not see them) or Qt's displays. With several displays the shell covers the whole desktop (the union of all displays)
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
        if (!overrideMonitors.isEmpty()) {   // displays given by hand (tests): the window covers their union
            QRect all;
            for (const QRect& r : std::as_const(overrideMonitors)) all = all.united(r);
            size = QSize(all.right() + 1, all.bottom() + 1);
        }
        shell.resize(size);
        shell.show();
    } else {
        shell.showFullScreen();
        // Without a window manager (an X session of its own) full-screen mode does not happen by itself: the size is set here
        if (QScreen* screen = shell.screen()) shell.setGeometry(screen->geometry());
    }
    shell.start();
    shell.applyMonitors();   // with several displays each has its own desktop; the taskbar on the primary display
    shell.prewarm();   // the frame and the start menu into memory before the first program gets to ask for a window

    // Window management starts only when the shell is visible. If another manager is running (or the environment is not X11),
    // Qonduit works as before: only its own windows.
    WindowManager wm(&shell);
    if (!parser.isSet(noWm)) {
        QString reason;
        if (wm.start(&reason)) shell.setWindowManager(&wm);
        else if (reason != "not an X11 environment") QTextStream(stdout) << "qonduit-host: window management not in use (" << reason << ")\n";
    }
    QTextStream(stdout) << "qonduit-host listening: " << socketPath << "\n" << Qt::flush;
    const int rc = app.exec();
    // WindowManager is destroyed before the server: tearing down the connections must no longer call it (using the destroyed object crashed the host at shutdown)
    shell.setWindowManager(nullptr);
    return rc;
}
