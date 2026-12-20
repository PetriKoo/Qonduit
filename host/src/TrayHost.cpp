#include "TrayHost.h"

#include <QBuffer>
#include <algorithm>
#include <QDBusAbstractAdaptor>
#include <QDBusArgument>
#include <QDBusContext>
#include <QDBusMessage>
#include <QDBusMetaType>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDBusServiceWatcher>
#include <QDBusVariant>
#include <QCoreApplication>
#include <QDBusConnectionInterface>
#include <QDebug>
#include <QFileInfo>
#include <QDateTime>
#include <QIcon>
#include <QImage>
#include <QPainter>
#include <QRegularExpression>

namespace {
const char* kWatcherService = "org.kde.StatusNotifierWatcher";
const char* kWatcherPath = "/StatusNotifierWatcher";
const char* kItemIface = "org.kde.StatusNotifierItem";

// a(iiay): an image as ARGB32 in network byte order
struct IconPix {
    int w = 0, h = 0;
    QByteArray data;
};
using IconPixList = QList<IconPix>;
QDBusArgument& operator<<(QDBusArgument& a, const IconPix& p) {
    a.beginStructure();
    a << p.w << p.h << p.data;
    a.endStructure();
    return a;
}
const QDBusArgument& operator>>(const QDBusArgument& a, IconPix& p) {
    a.beginStructure();
    a >> p.w >> p.h >> p.data;
    a.endStructure();
    return a;
}

// (sa(iiay)ss): icon, images, title, text
struct ToolTip {
    QString icon;
    IconPixList pixmaps;
    QString title, text;
};
QDBusArgument& operator<<(QDBusArgument& a, const ToolTip& t) {
    a.beginStructure();
    a << t.icon << t.pixmaps << t.title << t.text;
    a.endStructure();
    return a;
}
const QDBusArgument& operator>>(const QDBusArgument& a, ToolTip& t) {
    a.beginStructure();
    a >> t.icon >> t.pixmaps >> t.title >> t.text;
    a.endStructure();
    return a;
}

// dbusmenu: (ia{sv}av)
struct MenuNode {
    int id = 0;
    QVariantMap props;
    QList<MenuNode> children;
};
const QDBusArgument& operator>>(const QDBusArgument& a, MenuNode& n) {
    a.beginStructure();
    a >> n.id >> n.props;
    a.beginArray();
    while (!a.atEnd()) {
        QDBusVariant v;
        a >> v;
        MenuNode child;
        v.variant().value<QDBusArgument>() >> child;
        n.children.append(child);
    }
    a.endArray();
    a.endStructure();
    return a;
}

QString stripMnemonic(QString s) {
    s.replace("__", "\x01");
    s.remove('_');
    s.replace('\x01', '_');
    return s;
}

MenuEntry toEntry(const MenuNode& n) {
    MenuEntry e;
    const QString type = n.props.value("type").toString();
    e.id = QString::number(n.id);
    if (type == "separator") { e.kind = MenuEntry::Kind::Separator; return e; }
    e.label = stripMnemonic(n.props.value("label").toString());
    e.enabled = n.props.value("enabled", true).toBool();
    const QString toggle = n.props.value("toggle-type").toString();
    if (toggle == "checkmark" || toggle == "radio") {
        e.check = toggle == "radio" ? "radio" : "check";
        e.checked = n.props.value("toggle-state", 0).toInt() == 1;
    }
    // Icon: icon-data (PNG bytes) or icon-name (a theme icon)
    const QByteArray png = n.props.value("icon-data").toByteArray();
    if (!png.isEmpty() && png.size() < 256 * 1024) {
        e.icon = "data:image/png;base64," + QString::fromLatin1(png.toBase64());
    } else if (const QString iname = n.props.value("icon-name").toString(); !iname.isEmpty()) {
        const QIcon icon = QIcon::fromTheme(iname);
        if (!icon.isNull()) {
            QByteArray out;
            QBuffer buf(&out);
            buf.open(QIODevice::WriteOnly);
            icon.pixmap(32, 32).save(&buf, "PNG");
            e.icon = "data:image/png;base64," + QString::fromLatin1(out.toBase64());
        }
    }
    // Shortcut: aas, e.g. [["Control", "q"]] -> "Ctrl+Q"
    const QVariant sc = n.props.value("shortcut");
    if (sc.canConvert<QDBusArgument>()) {
        const QList<QStringList> combos = qdbus_cast<QList<QStringList>>(sc.value<QDBusArgument>());
        if (!combos.isEmpty()) {
            QStringList parts;
            for (QString k : combos.first()) {
                if (k == "Control") k = "Ctrl";
                else if (k.size() == 1) k = k.toUpper();
                parts << k;
            }
            e.shortcut = parts.join("+");
        }
    }
    if (n.props.value("children-display").toString() == "submenu" || !n.children.isEmpty()) {
        e.kind = MenuEntry::Kind::Submenu;
        for (const MenuNode& c : n.children) {
            if (!c.props.value("visible", true).toBool()) continue;
            e.children.append(toEntry(c));
        }
    }
    return e;
}
}  // namespace
Q_DECLARE_METATYPE(IconPix)
Q_DECLARE_METATYPE(IconPixList)
Q_DECLARE_METATYPE(ToolTip)

// --- StatusNotifierWatcher adapter --------------------------------------------------------------

class WatcherAdaptor : public QDBusAbstractAdaptor {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.StatusNotifierWatcher")
    Q_PROPERTY(QStringList RegisteredStatusNotifierItems READ registeredItems)
    Q_PROPERTY(bool IsStatusNotifierHostRegistered READ hostRegistered)
    Q_PROPERTY(int ProtocolVersion READ protocolVersion)
public:
    explicit WatcherAdaptor(TrayHost* host) : QDBusAbstractAdaptor(host), host_(host) {}
    QStringList registeredItems() const { return host_->registeredItems(); }
    bool hostRegistered() const { return true; }
    int protocolVersion() const { return 0; }

public slots:
    void RegisterStatusNotifierItem(const QString& service) { host_->registerItem(service, host_->callerService()); }
    void RegisterStatusNotifierHost(const QString& service) { host_->registerHost(service); }

signals:
    void StatusNotifierItemRegistered(const QString& service);
    void StatusNotifierItemUnregistered(const QString& service);
    void StatusNotifierHostRegistered();

private:
    friend class TrayHost;
    TrayHost* host_;
};

// --- TrayHost ------------------------------------------------------------------------------------

TrayHost::TrayHost(QObject* parent) : QObject(parent), bus_(QDBusConnection::sessionBus()) {
    qDBusRegisterMetaType<IconPix>();
    qDBusRegisterMetaType<IconPixList>();
    qDBusRegisterMetaType<ToolTip>();
}

TrayHost::~TrayHost() = default;

bool TrayHost::start() {
    if (running_) return true;
    if (!bus_.isConnected()) return false;
    // Our own host name: programs check that some host is registered
    const QString hostName = QString("org.kde.StatusNotifierHost-%1").arg(QCoreApplication::applicationPid());
    bus_.registerService(hostName);
    hosts_ << hostName;
    adaptor_ = new WatcherAdaptor(this);
    if (bus_.registerService(kWatcherService) && bus_.registerObject(kWatcherPath, this)) {
        mode_ = "watcher";
        watcher_ = new QDBusServiceWatcher(QString(), bus_, QDBusServiceWatcher::WatchForUnregistration, this);
        connect(watcher_, &QDBusServiceWatcher::serviceUnregistered, this, [this](const QString& name) {
            for (const Item& it : std::as_const(items_)) {
                if (it.service == name) { removeItem(it.key); break; }
            }
        });
        emit adaptor_->StatusNotifierHostRegistered();
    } else {
        delete adaptor_;
        adaptor_ = nullptr;
        startClientMode();   // another watcher (a desktop environment) already exists
    }
    running_ = true;
    return true;
}

void TrayHost::startClientMode() {
    mode_ = "client";
    QDBusMessage reg = QDBusMessage::createMethodCall(kWatcherService, kWatcherPath, kWatcherService, "RegisterStatusNotifierHost");
    reg << hosts_.first();
    bus_.asyncCall(reg);
    bus_.connect(kWatcherService, kWatcherPath, kWatcherService, "StatusNotifierItemRegistered", this, SLOT(onRemoteRegistered(QString)));
    bus_.connect(kWatcherService, kWatcherPath, kWatcherService, "StatusNotifierItemUnregistered", this, SLOT(onRemoteUnregistered(QString)));
    QDBusMessage get = QDBusMessage::createMethodCall(kWatcherService, kWatcherPath, "org.freedesktop.DBus.Properties", "Get");
    get << QString(kWatcherService) << "RegisteredStatusNotifierItems";
    auto* w = new QDBusPendingCallWatcher(bus_.asyncCall(get), this);
    connect(w, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher* cw) {
        QDBusPendingReply<QDBusVariant> r = *cw;
        if (!r.isError()) for (const QString& s : r.value().variant().toStringList()) onRemoteRegistered(s);
        cw->deleteLater();
    });
}

QStringList TrayHost::registeredItems() const {
    QStringList out;
    for (const Item& it : items_) out << it.service + it.path;
    return out;
}

void TrayHost::registerHost(const QString& service) {
    if (!hosts_.contains(service)) hosts_ << service;
}

void TrayHost::registerItem(const QString& arg, const QString& sender) {
    QString service = arg, path = "/StatusNotifierItem";
    if (arg.startsWith('/')) {
        service = sender;   // only a path: the service is the sender
        path = arg;
    } else if (const int i = arg.indexOf('/'); i > 0) {
        service = arg.left(i);
        path = arg.mid(i);
    }
    if (service.isEmpty()) return;
    addItem(service, path);
    if (adaptor_) emit adaptor_->StatusNotifierItemRegistered(service + path);
}

void TrayHost::onRemoteRegistered(const QString& s) {
    QString service = s, path = "/StatusNotifierItem";
    if (const int i = s.indexOf('/'); i > 0) { service = s.left(i); path = s.mid(i); }
    addItem(service, path);
}

void TrayHost::onRemoteUnregistered(const QString& s) {
    removeItem(s.contains('/') ? s : s + "/StatusNotifierItem");
}

void TrayHost::addItem(const QString& service, const QString& path) {
    const QString key = service + path;
    if (byKey_.contains(key)) return;
    Item item;
    item.id = nextId_++;
    item.service = service;
    item.path = path;
    item.key = key;
    items_.append(item);
    byKey_.insert(key, item.id);
    connectItemSignals(item);
    if (watcher_) watcher_->addWatchedService(service);   // the service disappearing removes the icon
    fetch(items_.last());
}

void TrayHost::removeItem(const QString& key) {
    for (int i = 0; i < items_.size(); ++i) {
        if (items_[i].key == key) {
            const Item it = items_.takeAt(i);
            byKey_.remove(key);
            if (watcher_) watcher_->removeWatchedService(it.service);
            if (adaptor_) emit adaptor_->StatusNotifierItemUnregistered(it.key);
            emit changed();
            return;
        }
    }
}

TrayHost::Item* TrayHost::find(int id) {
    for (Item& it : items_) if (it.id == id) return &it;
    return nullptr;
}

void TrayHost::connectItemSignals(const Item& item) {
    // Any change signal: the properties are fetched again (simple and fast enough)
    for (const char* sig : {"NewIcon", "NewAttentionIcon", "NewOverlayIcon", "NewTitle", "NewStatus", "NewToolTip"})
        bus_.connect(item.service, item.path, kItemIface, sig, this, SLOT(onItemChanged()));
}

void TrayHost::onItemChanged() {
    // The signal's sender is a unique bus name; the icon's service can be a well-known name
    const QString sender = QDBusContext::message().service();
    for (Item& it : items_) {
        if (it.service == sender || (bus_.interface() && bus_.interface()->serviceOwner(it.service).value() == sender)) fetch(it);
    }
}

void TrayHost::onMenuLayoutUpdated() {
    const QString sender = QDBusContext::message().service();
    for (const Item& it : std::as_const(items_)) {
        if (it.service == sender || (bus_.interface() && bus_.interface()->serviceOwner(it.service).value() == sender)) {
            if (openMenuId_ == it.id) emit menuChanged(it.id, openMenuPos_);
            return;
        }
    }
}

void TrayHost::fetch(Item& item) {
    QDBusMessage get = QDBusMessage::createMethodCall(item.service, item.path, "org.freedesktop.DBus.Properties", "GetAll");
    get << QString(kItemIface);
    const QString key = item.key;
    auto* w = new QDBusPendingCallWatcher(bus_.asyncCall(get), this);
    connect(w, &QDBusPendingCallWatcher::finished, this, [this, key](QDBusPendingCallWatcher* cw) {
        QDBusPendingReply<QVariantMap> r = *cw;
        cw->deleteLater();
        if (r.isError()) { removeItem(key); return; }   // does not implement the interface: off the list
        applyProps(key, r.value());
    });
}

QString TrayHost::iconFor(const QVariantMap& props, const QString& themePath) const {
    QImage img;
    const bool attention = props.value("Status").toString() == "NeedsAttention";
    const QString name = props.value(attention && !props.value("AttentionIconName").toString().isEmpty() ? "AttentionIconName" : "IconName").toString();
    if (!name.isEmpty()) {
        if (!themePath.isEmpty() && !QIcon::themeSearchPaths().contains(themePath)) QIcon::setThemeSearchPaths(QIcon::themeSearchPaths() << themePath);
        QIcon icon = QIcon::fromTheme(name);
        if (icon.isNull() && QFileInfo::exists(name)) icon = QIcon(name);   // for some the icon is a file path
        if (!icon.isNull()) img = icon.pixmap(32, 32).toImage();
    }
    if (img.isNull()) {   // IconPixmap: the largest is chosen
        const QVariant v = props.value(attention ? "AttentionIconPixmap" : "IconPixmap");
        IconPixList list = v.canConvert<QDBusArgument>() ? qdbus_cast<IconPixList>(v.value<QDBusArgument>()) : v.value<IconPixList>();
        IconPix best;
        for (const IconPix& p : std::as_const(list)) if (p.w * p.h > best.w * best.h && p.data.size() >= p.w * p.h * 4) best = p;
        if (best.w > 0) {
            QImage raw(best.w, best.h, QImage::Format_ARGB32);
            const uchar* d = reinterpret_cast<const uchar*>(best.data.constData());
            for (int y = 0; y < best.h; ++y) {
                QRgb* line = reinterpret_cast<QRgb*>(raw.scanLine(y));
                for (int x = 0; x < best.w; ++x, d += 4) line[x] = qRgba(d[1], d[2], d[3], d[0]);   // A R G B -> QRgb
            }
            img = raw.scaled(32, 32, Qt::KeepAspectRatio, Qt::SmoothTransformation);
        }
    }
    if (img.isNull()) return {};
    // An overlay icon (OverlayIconName / OverlayIconPixmap, e.g. a status mark) in the bottom-right corner at half size
    {
        QImage overlay;
        const QString oname = props.value("OverlayIconName").toString();
        if (!oname.isEmpty()) {
            const QIcon oi = QIcon::fromTheme(oname);
            if (!oi.isNull()) overlay = oi.pixmap(16, 16).toImage();
        }
        if (overlay.isNull()) {
            const QVariant ov = props.value("OverlayIconPixmap");
            const IconPixList olist = ov.canConvert<QDBusArgument>() ? qdbus_cast<IconPixList>(ov.value<QDBusArgument>()) : IconPixList();
            IconPix best;
            for (const IconPix& p : olist) if (p.w * p.h > best.w * best.h && p.data.size() >= p.w * p.h * 4) best = p;
            if (best.w > 0) {
                overlay = QImage(best.w, best.h, QImage::Format_ARGB32);
                const uchar* d = reinterpret_cast<const uchar*>(best.data.constData());
                for (int y = 0; y < best.h; ++y) {
                    QRgb* line = reinterpret_cast<QRgb*>(overlay.scanLine(y));
                    for (int x = 0; x < best.w; ++x, d += 4) line[x] = qRgba(d[1], d[2], d[3], d[0]);
                }
            }
        }
        if (!overlay.isNull()) {
            img = img.convertToFormat(QImage::Format_ARGB32_Premultiplied);
            QPainter p(&img);
            p.setRenderHint(QPainter::SmoothPixmapTransform);
            const int sz = img.width() / 2;
            p.drawImage(QRect(img.width() - sz, img.height() - sz, sz, sz), overlay);
        }
    }
    QByteArray png;
    QBuffer buf(&png);
    buf.open(QIODevice::WriteOnly);
    img.save(&buf, "PNG");
    return "data:image/png;base64," + QString::fromLatin1(png.toBase64());
}

void TrayHost::applyProps(const QString& key, const QVariantMap& props) {
    const int id = byKey_.value(key, -1);
    Item* item = id < 0 ? nullptr : find(id);
    if (!item) return;
    item->props = props;
    item->iconUrl = iconFor(props, props.value("IconThemePath").toString());
    const QVariant menu = props.value("Menu");
    item->menuPath = menu.canConvert<QDBusObjectPath>() ? menu.value<QDBusObjectPath>().path() : menu.toString();
    if (item->menuPath == "/") item->menuPath.clear();
    if (!item->menuPath.isEmpty() && !item->menuWatched) {   // updating the menu while it is open
        item->menuWatched = true;
        bus_.connect(item->service, item->menuPath, "com.canonical.dbusmenu", "LayoutUpdated", this, SLOT(onMenuLayoutUpdated()));
    }
    emit changed();
}

QVariantList TrayHost::model() const {
    QVariantList out;
    for (const Item& it : items_) {
        if (it.props.isEmpty()) continue;   // the data has not been fetched yet
        const QString status = it.props.value("Status").toString();
        if (status == "Passive") continue;   // hidden
        QString title = it.props.value("Title").toString();
        QString tip = title;
        const QVariant tt = it.props.value("ToolTip");
        if (tt.canConvert<QDBusArgument>()) {
            const ToolTip t = qdbus_cast<ToolTip>(tt.value<QDBusArgument>());
            if (!t.title.isEmpty()) tip = t.title;
            if (!t.text.isEmpty()) tip += "\n" + QString(t.text).remove(QRegularExpression("<[^>]*>"));   // the program can give HTML
        }
        if (title.isEmpty()) title = it.props.value("Id").toString();
        if (tip.isEmpty()) tip = title;
        const QString category = it.props.value("Category").toString();
        out.append(QVariantMap{{"id", it.id}, {"appId", it.props.value("Id").toString()}, {"category", category}, {"title", title}, {"tip", tip},
                               {"icon", it.iconUrl}, {"status", status}, {"hasMenu", !it.menuPath.isEmpty()}});
    }
    // Order: ApplicationStatus, Communications, SystemServices, Hardware, others; within each group the registration order
    auto rank = [](const QString& c) { return c == "ApplicationStatus" ? 0 : c == "Communications" ? 1 : c == "SystemServices" ? 2 : c == "Hardware" ? 3 : 4; };
    std::stable_sort(out.begin(), out.end(), [&](const QVariant& a, const QVariant& b) {
        return rank(a.toMap().value("category").toString()) < rank(b.toMap().value("category").toString());
    });
    return out;
}

void TrayHost::callItem(const Item& item, const QString& method, const QVariantList& args) {
    QDBusMessage m = QDBusMessage::createMethodCall(item.service, item.path, kItemIface, method);
    m.setArguments(args);
    bus_.asyncCall(m);
}

void TrayHost::activate(int id, const QPoint& pos) {
    if (Item* it = find(id)) {
        if (it->props.value("ItemIsMenu").toBool() && !it->menuPath.isEmpty()) { contextMenu(id, pos); return; }   // a menu only: it is opened
        callItem(*it, "Activate", {pos.x(), pos.y()});
    }
}

void TrayHost::secondaryActivate(int id, const QPoint& pos) {
    if (Item* it = find(id)) callItem(*it, "SecondaryActivate", {pos.x(), pos.y()});
}

void TrayHost::scroll(int id, int delta, bool horizontal) {
    if (Item* it = find(id)) callItem(*it, "Scroll", {delta, horizontal ? "horizontal" : "vertical"});
}

void TrayHost::contextMenu(int id, const QPoint& pos) {
    Item* it = find(id);
    if (!it) return;
    if (!it->menuPath.isEmpty()) fetchMenu(*it, pos);
    else callItem(*it, "ContextMenu", {pos.x(), pos.y()});   // the program shows its own menu
}

void TrayHost::fetchMenu(const Item& item, const QPoint& pos) {
    const int id = item.id;
    const QString service = item.service, path = item.menuPath;
    // AboutToShow before fetching the layout: the program can update its menu
    QDBusMessage about = QDBusMessage::createMethodCall(service, path, "com.canonical.dbusmenu", "AboutToShow");
    about << 0;
    bus_.asyncCall(about);
    QDBusMessage get = QDBusMessage::createMethodCall(service, path, "com.canonical.dbusmenu", "GetLayout");
    get << 0 << -1 << QStringList();
    auto* w = new QDBusPendingCallWatcher(bus_.asyncCall(get), this);
    connect(w, &QDBusPendingCallWatcher::finished, this, [this, id, pos](QDBusPendingCallWatcher* cw) {
        cw->deleteLater();
        const QDBusMessage reply = cw->reply();
        if (reply.type() != QDBusMessage::ReplyMessage || reply.arguments().size() < 2) { if (Item* it = find(id)) callItem(*it, "ContextMenu", {pos.x(), pos.y()}); return; }
        MenuNode root;
        reply.arguments().at(1).value<QDBusArgument>() >> root;
        QList<MenuEntry> entries;
        for (const MenuNode& c : root.children) {
            if (!c.props.value("visible", true).toBool()) continue;
            entries.append(toEntry(c));
        }
        // Consecutive separators and those at the edges are removed
        QList<MenuEntry> clean;
        for (const MenuEntry& e : entries) {
            if (e.kind == MenuEntry::Kind::Separator && (clean.isEmpty() || clean.last().kind == MenuEntry::Kind::Separator)) continue;
            clean.append(e);
        }
        while (!clean.isEmpty() && clean.last().kind == MenuEntry::Kind::Separator) clean.removeLast();
        if (!clean.isEmpty()) {
            openMenuId_ = id;
            openMenuPos_ = pos;
            emit menuReady(id, clean, pos);
        }
    });
}

void TrayHost::menuClosed() { openMenuId_ = 0; }

void TrayHost::menuClick(int id, int menuItem) {
    Item* it = find(id);
    if (!it || it->menuPath.isEmpty()) return;
    QDBusMessage m = QDBusMessage::createMethodCall(it->service, it->menuPath, "com.canonical.dbusmenu", "Event");
    m << menuItem << "clicked" << QVariant::fromValue(QDBusVariant(0)) << quint32(QDateTime::currentSecsSinceEpoch());
    bus_.asyncCall(m);
}

#include "TrayHost.moc"
