#include "Menus.h"

#include "IconRef.h"

#include <QJsonObject>
#include <QMenu>

namespace {

constexpr int kMaxDepth = 4;
constexpr int kMaxEntries = 300;

bool parseList(const QJsonValue& value, int depth, int* count, QList<MenuEntry>* out, QString* error) {
    if (!value.isArray()) { *error = "valikon pitää olla lista"; return false; }
    if (depth > kMaxDepth) { *error = "valikko on liian syvä (enintään 4 tasoa)"; return false; }
    for (const QJsonValue& v : value.toArray()) {
        if (!v.isObject()) { *error = "valikon kohdan pitää olla objekti"; return false; }
        if (++*count > kMaxEntries) { *error = "valikossa on liikaa kohtia (enintään 300)"; return false; }
        const QJsonObject o = v.toObject();
        const QString type = o.value("type").toString("item");
        MenuEntry e;
        if (type == "separator") {
            e.kind = MenuEntry::Kind::Separator;
        } else if (type == "item" || type == "header" || type == "submenu") {
            e.kind = type == "item" ? MenuEntry::Kind::Item : type == "header" ? MenuEntry::Kind::Header : MenuEntry::Kind::Submenu;
            if (!o.value("label").isString() || o.value("label").toString().isEmpty() || o.value("label").toString().size() > 200) {
                *error = "kohdalta '" + type + "' puuttuu label (enintään 200 merkkiä)";
                return false;
            }
            e.label = o.value("label").toString();
            e.enabled = o.value("enabled").toBool(true);
            if (o.contains("icon")) {   // valinnainen kuvake: kuvakeviite (theme:<nimi> tai path:/polku), ei oma kuvakenimi
                if (!o.value("icon").isString() || !IconRef::valid(o.value("icon").toString())) { *error = "icon: pitää olla theme:<nimi> tai path:/polku"; return false; }
                e.icon = o.value("icon").toString();
            }
            if (e.kind == MenuEntry::Kind::Item && o.contains("check")) {   // valintamerkki: "check" (ruksi) tai "radio"; `checked` kertoo tilan
                const QString c = o.value("check").toString();
                if (c != "check" && c != "radio") { *error = "check: pitää olla \"check\" tai \"radio\""; return false; }
                e.check = c;
                e.checked = o.value("checked").toBool(false);
            }
            if (e.kind == MenuEntry::Kind::Item) {
                e.id = o.value("id").toString();
                e.action = o.value("action").toString();
                if (e.id.size() > 128) { *error = "id on liian pitkä"; return false; }
                if (!e.action.isEmpty() && e.action != "shutdown") { *error = "tuntematon action: " + e.action; return false; }
                if (e.id.isEmpty() && e.action.isEmpty()) { *error = "kohdalla '" + e.label + "' pitää olla id tai action"; return false; }
            }
            if (e.kind == MenuEntry::Kind::Submenu && !parseList(o.value("items"), depth + 1, count, &e.children, error)) return false;
        } else {
            *error = "tuntematon valikon kohdan type: " + type;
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
        if (IconRef::isRef(e.icon)) o.insert("icon", e.icon);   // moduulin antama kuvakeviite (isännän omat data-URL-kuvakkeet jätetään pois)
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
