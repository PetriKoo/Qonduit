#include "IconRef.h"

#include <QBuffer>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QHash>
#include <QIcon>
#include <QImageReader>
#include <QRegularExpression>
#include <QSettings>
#include <QStandardPaths>

namespace IconRef {

constexpr qint64 kMaxFileBytes = 30 * 1024 * 1024;

bool isRef(const QString& icon) { return icon.startsWith("theme:") || icon.startsWith("path:"); }

bool valid(const QString& icon) {
    if (icon.startsWith("theme:")) {
        static const QRegularExpression re("^[A-Za-z0-9._+-]{1,128}$");
        return re.match(icon.mid(6)).hasMatch();
    }
    if (icon.startsWith("path:")) {
        const QString p = icon.mid(5);
        return p.startsWith('/') && p.size() <= 1024 && !p.contains(QChar(0));
    }
    return false;
}

QImage load(const QString& ref, int px) {
    if (ref.startsWith("theme:")) {
        const QIcon icon = QIcon::fromTheme(ref.mid(6));
        if (icon.isNull()) return {};
        return icon.pixmap(QSize(px, px)).toImage();
    }
    if (ref.startsWith("path:")) {
        const QFileInfo fi(ref.mid(5));
        if (!fi.isFile() || fi.size() > kMaxFileBytes) return {};
        QImageReader reader(fi.absoluteFilePath());
        reader.setAutoTransform(true);
        const QSize sz = reader.size();
        if (sz.isValid() && (sz.width() > px || sz.height() > px)) reader.setScaledSize(sz.scaled(px, px, Qt::KeepAspectRatio));
        return reader.read();
    }
    return {};
}

QString dataUrl(const QString& ref, int px) {
    static QHash<QString, QString> cache;
    const QString key = ref + "@" + QString::number(px);
    auto it = cache.constFind(key);
    if (it != cache.constEnd()) return it.value();
    QString url;
    const QImage img = load(ref, px);
    if (!img.isNull()) {
        QByteArray png;
        QBuffer buf(&png);
        buf.open(QIODevice::WriteOnly);
        img.save(&buf, "PNG");
        url = "data:image/png;base64," + QString::fromLatin1(png.toBase64());
    }
    if (cache.size() > 2000) cache.clear();
    cache.insert(key, url);
    return url;
}

void initTheme() {
    QString name = qEnvironmentVariable("QONDUIT_ICON_THEME");
    if (name.isEmpty()) {
        const QString gtk = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + "/gtk-3.0/settings.ini";
        if (QFileInfo::exists(gtk)) name = QSettings(gtk, QSettings::IniFormat).value("Settings/gtk-icon-theme-name").toString();
    }
    auto installed = [](const QString& n) {
        for (const QString& dir : QIcon::themeSearchPaths()) if (QFileInfo::exists(dir + "/" + n + "/index.theme")) return true;
        return false;
    };
    if (name.isEmpty() || !installed(name)) {
        name.clear();
        for (const char* candidate : {"Yaru", "Adwaita", "hicolor"}) if (installed(candidate)) { name = candidate; break; }
    }
    if (!name.isEmpty()) QIcon::setThemeName(name);
    QIcon::setFallbackThemeName("hicolor");
}

}  // namespace IconRef
