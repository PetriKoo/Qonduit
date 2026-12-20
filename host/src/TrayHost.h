#pragma once

#include "Menus.h"

#include <QDBusConnection>
#include <QDBusContext>
#include <QDBusMessage>
#include <QHash>
#include <QList>
#include <QObject>
#include <QPoint>
#include <QString>
#include <QStringList>
#include <QVariantList>
#include <QVariantMap>
#include <functional>

class QDBusServiceWatcher;
class WatcherAdaptor;

/// The notification area (system tray) with D-Bus's StatusNotifierItem protocol: the host is the StatusNotifierWatcher (if no one else is) and a StatusNotifierHost.
/// Programs register their icons, the host fetches their data and gives the list to the taskbar's QML (`model()`); clicks and menus
/// are passed back to the programs. The menu is fetched with the com.canonical.dbusmenu interface and shown as the host's context menu.
class TrayHost : public QObject, protected QDBusContext {
    Q_OBJECT
public:
    explicit TrayHost(QObject* parent = nullptr);
    ~TrayHost() override;

    /// Registers on the session bus; false if there is no bus.
    bool start();
    bool running() const { return running_; }
    /// "watcher" (the host owns the StatusNotifierWatcher) or "client" (another watcher already existed); empty if not running.
    QString mode() const { return mode_; }

    /// The visible icons for the QML: id, title, tip, icon (data URL), status, hasMenu.
    QVariantList model() const;

    /// Actions for an icon (id as in the model); coordinates on the screen.
    void activate(int id, const QPoint& pos);
    void secondaryActivate(int id, const QPoint& pos);
    void scroll(int id, int delta, bool horizontal);
    /// Context menu: a dbusmenu menu is returned with the `menuReady` signal, otherwise the program's ContextMenu is called.
    void contextMenu(int id, const QPoint& pos);
    /// A chosen dbusmenu entry (MenuEntry::id is the dbusmenu entry's number).
    void menuClick(int id, int menuItem);
    /// The menu was closed (updates are no longer followed).
    void menuClosed();

    /// Called by the watcher adapter: registration (`service` is the string given by the program, `sender` the sender's bus name).
    void registerItem(const QString& service, const QString& sender);
    void registerHost(const QString& service);
    QStringList registeredItems() const;
    /// The sender of the D-Bus call being handled (only during the call).
    QString callerService() const { return QDBusContext::message().service(); }

signals:
    void changed();
    /// The layout of the open dbusmenu menu changed (LayoutUpdated): the menu is fetched again at the same place.
    void menuChanged(int id, const QPoint& pos);
    void menuReady(int id, const QList<MenuEntry>& entries, const QPoint& pos);

private slots:
    void onRemoteRegistered(const QString& service);
    void onRemoteUnregistered(const QString& service);
    void onItemChanged();
    void onMenuLayoutUpdated();

private:
    struct Item {
        int id = 0;
        QString service, path, key;
        QVariantMap props;
        QString iconUrl;
        QString menuPath;
        bool menuWatched = false;
    };

    void addItem(const QString& service, const QString& path);
    void removeItem(const QString& key);
    void fetch(Item& item);
    void applyProps(const QString& key, const QVariantMap& props);
    QString iconFor(const QVariantMap& props, const QString& themePath) const;
    Item* find(int id);
    void callItem(const Item& item, const QString& method, const QVariantList& args);
    void fetchMenu(const Item& item, const QPoint& pos);
    void connectItemSignals(const Item& item);
    void startClientMode();

    bool running_ = false;
    QString mode_;
    QDBusConnection bus_;
    QDBusServiceWatcher* watcher_ = nullptr;
    WatcherAdaptor* adaptor_ = nullptr;
    QList<Item> items_;
    QHash<QString, int> byKey_;
    int nextId_ = 1;
    QStringList hosts_;
    int openMenuId_ = 0;
    QPoint openMenuPos_;
};
