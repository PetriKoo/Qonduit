#pragma once

#include <QJsonArray>
#include <QJsonValue>
#include <QList>
#include <QString>
#include <functional>

class QMenu;

/// One menu entry (protocol.md chapter 10). The module defines the menus; the host draws them.
struct MenuEntry {
    enum class Kind { Item, Separator, Header, Submenu };

    Kind kind = Kind::Item;
    QString id;       // the event's identifier for the module
    QString label;
    QString action;   // a built-in action (now only "shutdown"), or empty
    bool enabled = true;
    QList<MenuEntry> children;   // submenu
    // icon and shortcut only in menus the host builds itself (the notification area's dbusmenu); empty in the module's menus
    QString icon;       // the image as a data URL
    QString shortcut;   // the shortcut's text, e.g. "Ctrl+Q"
    QString check;      // "", "check" or "radio" (in the module's menu the field `check`, 2.14)
    bool checked = false;
};

namespace Menus {

/// Reads a menu from JSON and validates it. On an error an empty list is returned and `error` tells the reason.
QList<MenuEntry> parse(const QJsonValue& value, QString* error);

/// The menu as JSON (testing).
QJsonArray toJson(const QList<MenuEntry>& entries);

/// Finds an entry by its identifier (depth-first; only selectable entries).
const MenuEntry* find(const QList<MenuEntry>& entries, const QString& id);

/// Builds a Qt menu; a copy of the chosen entry is given to the `onTriggered` function.
void populate(QMenu* menu, const QList<MenuEntry>& entries, const std::function<void(const MenuEntry&)>& onTriggered);

}  // namespace Menus
