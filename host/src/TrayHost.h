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

/// Ilmoitusalue (system tray) D-Bus:in StatusNotifierItem-protokollalla: isäntä on StatusNotifierWatcher (jos kukaan muu ei ole) ja StatusNotifierHost.
/// Ohjelmat rekisteröivät kuvakkeensa, isäntä hakee niiden tiedot ja antaa listan tehtäväpalkin QML:lle (`model()`); klikkaukset ja valikot
/// välitetään takaisin ohjelmille. Valikko haetaan com.canonical.dbusmenu-rajapinnalla ja näytetään isännän kontekstivalikkona.
class TrayHost : public QObject, protected QDBusContext {
    Q_OBJECT
public:
    explicit TrayHost(QObject* parent = nullptr);
    ~TrayHost() override;

    /// Rekisteröityy istuntobussiin; false, jos väylää ei ole.
    bool start();
    bool running() const { return running_; }
    /// "watcher" (isäntä omistaa StatusNotifierWatcherin) tai "client" (toinen watcher oli jo olemassa); tyhjä, jos ei käynnissä.
    QString mode() const { return mode_; }

    /// Näkyvät kuvakkeet QML:lle: id, title, tip, icon (data-URL), status, hasMenu.
    QVariantList model() const;

    /// Toiminnot kuvakkeelle (id kuten mallissa); koordinaatit ruudulla.
    void activate(int id, const QPoint& pos);
    void secondaryActivate(int id, const QPoint& pos);
    void scroll(int id, int delta, bool horizontal);
    /// Kontekstivalikko: dbusmenu-valikko palautetaan `menuReady`-signaalilla, muuten kutsutaan ohjelman ContextMenu.
    void contextMenu(int id, const QPoint& pos);
    /// Valittu dbusmenu-kohta (MenuEntry::id on dbusmenun kohdan numero).
    void menuClick(int id, int menuItem);
    /// Valikko suljettiin (päivityksiä ei enää seurata).
    void menuClosed();

    /// Watcher-adapterin kutsuma: rekisteröinti (`service` on ohjelman antama merkkijono, `sender` lähettäjän väylänimi).
    void registerItem(const QString& service, const QString& sender);
    void registerHost(const QString& service);
    QStringList registeredItems() const;
    /// Käsiteltävän D-Bus-kutsun lähettäjä (vain kutsun aikana).
    QString callerService() const { return QDBusContext::message().service(); }

signals:
    void changed();
    /// Avoimen dbusmenu-valikon asettelu muuttui (LayoutUpdated): valikko haetaan uudelleen samaan kohtaan.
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
