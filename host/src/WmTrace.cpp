#include "WmTrace.h"

#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QMutex>
#include <QStandardPaths>

namespace {
QFile g_file;
QElapsedTimer g_clock;
bool g_on = false;
bool g_init = false;
QMutex g_mutex;

void init() {
    g_init = true;
    if (qEnvironmentVariable("QONDUIT_WM_TRACE") != "1") return;
    QString path = qEnvironmentVariable("QONDUIT_WM_TRACE_FILE");
    if (path.isEmpty()) {
        QString cache = qEnvironmentVariable("XDG_CACHE_HOME");
        if (cache.isEmpty()) cache = QDir::homePath() + "/.cache";
        QDir().mkpath(cache + "/pkdesktop");
        path = cache + "/pkdesktop/wm-trace.log";
    }
    if (QFile::exists(path) && QFileInfo(path).size() > 30 * 1024 * 1024) QFile::rename(path, path + ".1");   // at most about 60 MB in total
    g_file.setFileName(path);
    if (!g_file.open(QIODevice::WriteOnly | QIODevice::Append | QIODevice::Text)) return;
    g_on = true;
    g_clock.start();
    g_file.write(("=== " + QDateTime::currentDateTime().toString("yyyy-MM-dd HH:mm:ss") + " the window management conversation log begins ===\n").toUtf8());
    g_file.flush();
}
}  // namespace

bool wmTraceOn() {
    if (!g_init) init();
    return g_on;
}

void wmTrace(const QString& line) {
    if (!wmTraceOn()) return;
    QMutexLocker lock(&g_mutex);
    g_file.write(QString("%1 [WM window management] %2\n").arg(QDateTime::currentDateTime().toString("HH:mm:ss.zzz"), line).toUtf8());
    g_file.flush();
}
