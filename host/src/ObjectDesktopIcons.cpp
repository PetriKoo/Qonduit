#include "ObjectDesktopInternal.h"

QPixmap ObjectDesktop::loadIcon(const QString& name, const QImage& custom, bool onDark, const QString& fallbackLetter) {
    QImage img = custom;
    if (img.isNull() && IconRef::isRef(name)) img = IconRef::load(name, Theme::instance().metric("icon_size") * 2);   // a theme icon or an image file
    if (img.isNull() && !name.isEmpty() && !name.contains('/') && !IconRef::isRef(name)) {   // a file name only, no path
        for (const QString& dir : {specDir_ + "/icons", cacheDir_ + "/icons"}) {
            if (QFileInfo::exists(dir + "/" + name) && img.load(dir + "/" + name)) break;
        }
    }
    if (img.isNull()) {   // placeholder: a grey square and the type's first letter
        const int kIconSize = Theme::instance().metric("icon_size");
        QPixmap pm(kIconSize, kIconSize);
        pm.fill(Qt::transparent);
        QPainter p(&pm);
        p.setRenderHint(QPainter::Antialiasing);
        p.setBrush(QColor(150, 156, 180));
        p.setPen(Qt::NoPen);
        p.drawRoundedRect(pm.rect().adjusted(3, 3, -3, -3), 10, 10);
        p.setPen(Qt::white);
        QFont f = p.font();
        f.setBold(true);
        f.setPixelSize(24);
        p.setFont(f);
        p.drawText(pm.rect(), Qt::AlignCenter, fallbackLetter.left(1).toUpper());
        return pm;
    }
    const int iconPx = Theme::instance().metric("icon_size");
    img = img.convertToFormat(QImage::Format_ARGB32).scaled(iconPx, iconPx, Qt::KeepAspectRatio, Qt::SmoothTransformation);
    if (onDark && isDarkMono(img)) {
        const QColor tint = Theme::instance().color("desktop_icon_tint");
        for (int y = 0; y < img.height(); ++y)
            for (int x = 0; x < img.width(); ++x) img.setPixel(x, y, qRgba(tint.red(), tint.green(), tint.blue(), qAlpha(img.pixel(x, y))));
    }
    return QPixmap::fromImage(img);
}

QImage ObjectDesktop::customIcon(ClientConnection* owner, const QString& name) const {
    return name.isEmpty() ? QImage() : customIcons_.value(owner).images.value(name);
}

// The icon: the object's own name if it is found, otherwise the type's; for each first the image sent by the module, then a file from the host's
// folder, and last the placeholder. Returns the name to use (or the type's name for the placeholder) and the source.
QString ObjectDesktop::resolveIcon(const SceneItem& item, QString* name) const {
    const TypeDef* t = scene_.typeOfItem(item);
    const QString candidates[2] = {item.icon, t ? t->icon : QString()};
    for (const QString& n : candidates) {
        if (n.isEmpty()) continue;
        if (IconRef::isRef(n)) {   // a theme:/path: reference: used if the image is found
            if (!IconRef::load(n, 16).isNull()) { *name = n; return n.startsWith("theme:") ? "theme" : "path"; }
            continue;
        }
        if (!customIcon(item.owner, n).isNull()) { *name = n; return "module"; }
        if (!n.contains('/')) {
            for (const QString& dir : {specDir_ + "/icons", cacheDir_ + "/icons"}) if (QFileInfo::exists(dir + "/" + n)) { *name = n; return "file"; }
        }
    }
    *name = candidates[1];
    return "placeholder";
}

QString ObjectDesktop::iconSource(const SceneItem& item) const {
    QString name;
    return resolveIcon(item, &name);
}

QPixmap ObjectDesktop::iconPixmap(const SceneItem& item, bool onDark) {
    QString icon;
    resolveIcon(item, &icon);
    const QString cacheKey = QString("%1|%2|%3|%4").arg(item.owner ? item.owner->clientId() : 0).arg(icon, onDark ? "d" : "l", icon.isEmpty() ? item.type : QString());
    auto it = iconCache_.constFind(cacheKey);
    if (it != iconCache_.constEnd()) return it.value();
    const QPixmap pm = loadIcon(icon, customIcon(item.owner, icon), onDark, item.type);
    iconCache_.insert(cacheKey, pm);
    return pm;
}

QString ObjectDesktop::iconDataUrl(const SceneItem& item, bool onDark) {
    static QHash<qint64, QString> cache;
    const QPixmap pm = iconPixmap(item, onDark);
    if (pm.isNull()) return {};
    QString& url = cache[pm.cacheKey()];
    if (url.isEmpty()) {
        QByteArray png;
        QBuffer buf(&png);
        buf.open(QIODevice::WriteOnly);
        pm.save(&buf, "PNG");
        url = "data:image/png;base64," + QString::fromLatin1(png.toBase64());
    }
    return url;
}

bool ObjectDesktop::defineIcon(ClientConnection* client, const QJsonObject& m, QString* code, QString* error) {
    constexpr int kMaxIconBytes = 512 * 1024, kMaxIconsPerClient = 500, kMaxPixels = 1024;
    constexpr qint64 kMaxTotalBytes = 16 * 1024 * 1024;
    auto bad = [&](const QString& msg) {
        *code = "bad_icon";
        *error = msg;
        return false;
    };
    const QString name = m.value("icon").toString();
    if (!m.value("icon").isString() || name.isEmpty() || !validIconName(name)) return bad("icon: an icon name (letters, digits, dot, underscore, hyphen; at most 64 characters, no path)");
    if (!m.value("data").isString()) return bad("data: the image as a base64-encoded string");
    const auto decoded = QByteArray::fromBase64Encoding(m.value("data").toString().toLatin1(), QByteArray::AbortOnBase64DecodingErrors);
    if (!decoded) return bad("data: invalid base64");
    const QByteArray bytes = *decoded;
    if (bytes.isEmpty() || bytes.size() > kMaxIconBytes) return bad(QString("data: the image's size 1–%1 bytes").arg(kMaxIconBytes));
    QBuffer buf;
    buf.setData(bytes);
    buf.open(QIODevice::ReadOnly);
    QImageReader reader(&buf);
    const QByteArray format = reader.format();
    if (format != "png" && format != "jpeg" && format != "gif" && format != "bmp") return bad("data: the image's format must be PNG, JPEG, GIF or BMP");
    const QSize size = reader.size();
    if (!size.isValid() || size.width() > kMaxPixels || size.height() > kMaxPixels) return bad(QString("data: an image of at most %1×%1 pixels").arg(kMaxPixels));
    const QImage img = reader.read();
    if (img.isNull()) return bad("data: the image cannot be read");
    CustomIcons& mine = customIcons_[client];
    const qint64 old = mine.images.contains(name) ? qint64(mine.images.value(name).sizeInBytes()) : 0;
    if (!mine.images.contains(name) && mine.images.size() >= kMaxIconsPerClient) return bad("too many icons (at most 500)");
    if (mine.bytes - old + img.sizeInBytes() > kMaxTotalBytes) return bad("the icons' total size exceeds the limit (16 MB)");
    mine.bytes += img.sizeInBytes() - old;
    mine.images.insert(name, img);
    // A new or replaced image: the module's icons are redrawn (also those that fell back to the type's icon because it was missing)
    iconCache_.clear();
    for (const SceneItem& i : scene_.itemsOf(client)) emit scene_.itemChanged(i.key);
    return true;
}
