#include "Menus.h"

#include "IconRef.h"

#include <QJsonObject>
#include <QMenu>

namespace {

constexpr int kMaxDepth = 4;
constexpr int kMaxEntries = 300;

bool parseList(const QJsonValue& value, int depth, int* count, QList<MenuEntry>* out, QString* error) {
    if (!value.isArray()) { *error = "a menu must be a list"; return false; }
    if (depth > kMaxDepth) { *error = "the menu is too deep (at most 4 levels)"; return false; }
    for (const QJsonValue& v : value.toArray()) {
        if (!v.isObject()) { *error = "a menu entry must be an object"; return false; }
        if (++*count > kMaxEntries) { *error = "the menu has too many entries (at most 300)"; return false; }
        const QJsonObject o = v.toObject();
        const QString type = o.value("type").toString("item");
        MenuEntry e;
        if (type == "separator") {
            e.kind = MenuEntry::Kind::Separator;
        } else if (type == "item" || type == "header" || type == "submenu") {
            e.kind = type == "item" ? MenuEntry::Kind::Item : type == "header" ? MenuEntry::Kind::Header : MenuEntry::Kind::Submenu;
            if (!o.value("label").isString() || o.value("label").toString().isEmpty() || o.value("label").toString().size() > 200) {
                *error = "entry '" + type + "' has no label (at most 200 characters)";
                return false;
            }
            e.label = o.value("label").toString();
            e.enabled = o.value("enabled").toBool(true);
            if (o.contains("icon")) {   // an optional icon: an icon reference (theme:<name> or path:/path), not an own icon name
                if (!o.value("icon").isString() || !IconRef::valid(o.value("icon").toString())) { *error = "icon: must be theme:<name> or path:/path"; return false; }
                e.icon = o.value("icon").toString();
            }
            if (e.kind == MenuEntry::Kind::Item && o.contains("check")) {   // a check mark: "check" (a tick) or "radio"; `checked` tells the state
                const QString c = o.value("check").toString();
                if (c != "check" && c != "radio") { *error = "check: must be \"check\" or \"radio\""; return false; }
                e.check = c;
                e.checked = o.value("checked").toBool(false);
            }
            if (e.kind == MenuEntry::Kind::Item) {
                e.id = o.value("id").toString();
                e.action = o.value("action").toString();
                if (e.id.size() > 128) { *error = "id is too long"; return false; }
                if (!e.action.isEmpty() && e.action != "shutdown") { *error = "unknown action: " + e.action; return false; }
                if (e.id.isEmpty() && e.action.isEmpty()) { *error = "entry '" + e.label + "' must have an id or an action"; return false; }
            }
            if (e.kind == MenuEntry::Kind::Submenu && !parseList(o.value("items"), depth + 1, count, &e.children, error)) return false;
        } else {
            *error = "unknown menu entry type: " + type;
            return false;
        }
        out->append(e);
    }
    return true;
}

}  // namespace

QList<MenuEntry> Menus::parse(const QJsonValue& value, QString* error) {
    QList<MenuEntry> out;
    int count = 0;
    if (!parseList(value, 1, &count, &out, error)) return {};
    return out;
}

QJsonArray Menus::toJson(const QList<MenuEntry>& entries) {
    QJsonArray arr;
    for (const MenuEntry& e : entries) {
        QJsonObject o;
        switch (e.kind) {
        case MenuEntry::Kind::Separator: o = {{"type", "separator"}}; break;
        case MenuEntry::Kind::Header: o = {{"type", "header"}, {"label", e.label}}; break;
        case MenuEntry::Kind::Submenu: o = {{"type", "submenu"}, {"label", e.label}, {"items", toJson(e.children)}}; break;
        case MenuEntry::Kind::Item: o = {{"type", "item"}, {"id", e.id}, {"label", e.label}, {"enabled", e.enabled}, {"action", e.action}}; break;
        }
        if (e.kind == MenuEntry::Kind::Item && !e.check.isEmpty()) { o.insert("check", e.check); o.insert("checked", e.checked); }
        if (IconRef::isRef(e.icon)) o.insert("icon", e.icon);   // an icon reference given by the module (the host's own data URL icons are left out)
        arr.append(o);
    }
    return arr;
}

const MenuEntry* Menus::find(const QList<MenuEntry>& entries, const QString& id) {
    for (const MenuEntry& e : entries) {
        if (e.kind == MenuEntry::Kind::Item && e.id == id) return &e;
        if (e.kind == MenuEntry::Kind::Submenu) {
            if (const MenuEntry* f = find(e.children, id)) return f;
        }
    }
    return nullptr;
}

void Menus::populate(QMenu* menu, const QList<MenuEntry>& entries, const std::function<void(const MenuEntry&)>& onTriggered) {
    for (const MenuEntry& e : entries) {
        switch (e.kind) {
        case MenuEntry::Kind::Separator:
            menu->addSeparator();
            break;
        case MenuEntry::Kind::Header:
            menu->addAction(e.label)->setEnabled(false);
            break;
        case MenuEntry::Kind::Submenu: {
            QMenu* sub = menu->addMenu(e.label);
            sub->setEnabled(e.enabled);
            populate(sub, e.children, onTriggered);
            break;
        }
        case MenuEntry::Kind::Item: {
            QAction* a = menu->addAction(e.label);
            a->setEnabled(e.enabled);
            QObject::connect(a, &QAction::triggered, menu, [e, onTriggered] { onTriggered(e); });
            break;
        }
        }
    }
}
