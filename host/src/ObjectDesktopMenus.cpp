#include "PopupGuard.h"
#include "ObjectDesktopInternal.h"

namespace {
// The menu's rows for the QML; the selectable (Item) entries are numbered in a depth-first search and copied into the `flat` list
QVariantList menuRows(const QList<MenuEntry>& entries, QList<MenuEntry>* flat) {
    QVariantList rows;
    for (const MenuEntry& e : entries) {
        QVariantMap row{{"label", e.label}, {"enabled", e.enabled}};
        if (!e.icon.isEmpty()) row.insert("icon", IconRef::isRef(e.icon) ? IconRef::dataUrl(e.icon, 32) : e.icon);   // reference -> data URL
        if (!e.shortcut.isEmpty()) row.insert("shortcut", e.shortcut);
        if (!e.check.isEmpty()) { row.insert("check", e.check); row.insert("checked", e.checked); }
        switch (e.kind) {
        case MenuEntry::Kind::Separator: row.insert("kind", "separator"); break;
        case MenuEntry::Kind::Header: row.insert("kind", "header"); break;
        case MenuEntry::Kind::Submenu: row.insert("kind", "submenu"); row.insert("children", menuRows(e.children, flat)); break;
        case MenuEntry::Kind::Item: row.insert("kind", "item"); row.insert("ref", int(flat->size())); flat->append(e); break;
        }
        rows.append(row);
    }
    return rows;
}

// The fallback menu: the same numbering as the QML rows
void fillMenu(QMenu* menu, const QList<MenuEntry>& entries, int* counter, const std::function<void(int, const MenuEntry&)>& cb) {
    for (const MenuEntry& e : entries) {
        switch (e.kind) {
        case MenuEntry::Kind::Separator: menu->addSeparator(); break;
        case MenuEntry::Kind::Header: menu->addAction(e.label)->setEnabled(false); break;
        case MenuEntry::Kind::Submenu: {
            QMenu* sub = menu->addMenu(e.label);
            sub->setEnabled(e.enabled);
            fillMenu(sub, e.children, counter, cb);
            break;
        }
        case MenuEntry::Kind::Item: {
            QAction* a = menu->addAction(e.shortcut.isEmpty() ? e.label : e.label + "\t" + e.shortcut);
            a->setEnabled(e.enabled);
            if (!e.check.isEmpty()) { a->setCheckable(true); a->setChecked(e.checked); }
            if (e.icon.startsWith("data:image/png;base64,")) {
                QPixmap pm;
                if (pm.loadFromData(QByteArray::fromBase64(e.icon.mid(22).toLatin1()), "PNG")) a->setIcon(QIcon(pm));
            }
            const int ref = (*counter)++;
            QObject::connect(a, &QAction::triggered, menu, [cb, ref, e] { cb(ref, e); });
            break;
        }
        }
    }
}
}  // namespace

void ObjectDesktop::popupMenu(const QPoint& globalPos, const QList<MenuEntry>& entries, std::function<void(int, const MenuEntry&)> onTriggered) {
    if (entries.isEmpty()) return;
    if (contextMenu_) contextMenu_->close();
    const QString contextQml = ShellQml::instance().source("contextmenu");
    if (!contextQml.isEmpty()) {
        auto flat = std::make_shared<QList<MenuEntry>>();
        QVariantMap colors;
        for (const char* k : {"panel_bg", "panel_text", "accent", "field_border"}) colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
        QVariantMap data = ShellQml::instance().data("contextmenu");
        data.insert("colors", colors);
        data.insert("items", menuRows(entries, flat.get()));
        data.insert("itemsNonce", 1);
        auto* view = new QmlView(nullptr, "contextmenu", data);
        QString err;
        ShellQml::instance().watch(view, "contextmenu");
        view->setWindowFlags(Qt::Popup | Qt::FramelessWindowHint);
        view->setAttribute(Qt::WA_DeleteOnClose);
        view->setResizeMode(QQuickWidget::SizeViewToRootObject);
        view->setMinimumSize(0, 0);
        if (view->load(contextQml, &err)) {
            connect(view, &QmlView::qmlEvent, view, [view, flat, onTriggered](const QString& name, const QJsonValue& value) {
                if (name == "close") { view->close(); return; }
                if (name != "choose") return;
                const int ref = value.toObject().value("ref").toInt(-1);
                view->close();
                if (ref >= 0 && ref < flat->size()) QTimer::singleShot(0, [onTriggered, ref, e = flat->at(ref)] { onTriggered(ref, e); });   // the menu closes before the action
            });
            contextMenu_ = view;
            QQuickItem* root = view->rootObject();
            // The height becomes exact only after the rows are created: the position is computed again and kept inside the screen
            auto place = [view, root, globalPos] {
                const int w = root ? int(root->width()) : 240, h = root ? int(root->height()) : 100;
                const QRect avail = (QGuiApplication::screenAt(globalPos) ? QGuiApplication::screenAt(globalPos) : QGuiApplication::primaryScreen())->availableGeometry();
                int x = globalPos.x(), y = globalPos.y();
                if (x + w > avail.right()) x = qMax(avail.left(), avail.right() - w);
                if (y + h > avail.bottom()) y = qMax(avail.top(), globalPos.y() - h);
                view->move(x, y);
            };
            if (root) {
                view->resize(int(root->width()), int(root->height()));
                connect(root, &QQuickItem::heightChanged, view, place);
            }
            place();
            view->show();
            PopupGuard::install(view);
            view->setFocus();
            if (root) root->forceActiveFocus();
            return;
        }
        ShellQml::instance().reportError("contextmenu", err);
        delete view;
    }
    QMenu menu;
    int counter = 0;
    fillMenu(&menu, entries, &counter, onTriggered);
    menu.exec(globalPos);
}

// --- Menus ----------------------------------------------------------------------------------------

// The icon's menu: the type's own, or the default (Open, Delete…). "open" and "delete" are identifiers the host knows.
QList<MenuEntry> ObjectDesktop::itemMenu(const QString& itemKey) const {
    const SceneItem* item = scene_.find(itemKey);
    if (!item) return {};
    const TypeDef* t = scene_.typeOfItem(*item);
    if (t && t->hasMenu) return t->menu;
    MenuEntry open, rename, del;
    open.id = "open";
    open.label = uiText("item.open");
    rename.id = "rename";
    rename.label = uiText("item.rename");
    del.id = "delete";
    del.label = uiText("item.delete");
    return {open, rename, del};
}

void ObjectDesktop::triggerItemMenu(const QString& itemKey, const MenuEntry& entry) {
    const SceneItem* item = scene_.find(itemKey);
    if (!item) return;
    if (entry.id == "open") openItem(itemKey);
    else if (entry.id == "delete") requestDelete(itemKey);
    else if (entry.id == "rename") beginRename(itemKey);
    else if (!entry.id.isEmpty()) item->owner->send({{"event", "item_menu"}, {"item_id", item->id}, {"id", entry.id}});
}

void ObjectDesktop::setDesktopMenu(ClientConnection* client, const QList<MenuEntry>& entries) {
    for (auto& p : desktopMenus_) {
        if (p.first == client) {
            p.second = entries;
            return;
        }
    }
    desktopMenus_.append({client, entries});
}

QList<BackgroundItem> ObjectDesktop::backgroundItems(const QString& containerKey) const {
    QList<BackgroundItem> list;
    for (const Creatable& c : creatableIn(containerKey)) {
        BackgroundItem b;
        b.create = true;
        b.client = c.client;
        b.typeId = c.def.id;
        b.entry.id = "new:" + c.def.id;
        b.entry.label = uiFormat("item.new", {{"type", c.def.label}});
        list.append(b);
    }
    auto addCustom = [&](ClientConnection* client, const QList<MenuEntry>& entries) {
        if (entries.isEmpty()) return;
        if (!list.isEmpty() && list.last().entry.kind != MenuEntry::Kind::Separator) {
            BackgroundItem sep;
            sep.entry.kind = MenuEntry::Kind::Separator;
            list.append(sep);
        }
        for (const MenuEntry& e : entries) {
            BackgroundItem b;
            b.entry = e;
            b.client = client;
            list.append(b);
        }
    };
    if (containerKey == Scene::rootKey()) {
        for (const auto& p : desktopMenus_) addCustom(p.first, p.second);
    } else if (const SceneItem* cont = scene_.find(containerKey)) {
        if (const TypeDef* t = scene_.typeOfItem(*cont)) addCustom(cont->owner, t->backgroundMenu);
    }
    return list;
}

void ObjectDesktop::triggerBackground(const QString& containerKey, const BackgroundItem& item, const QPoint& pos, QWidget* dialogParent, bool useDialog) {
    if (item.entry.kind != MenuEntry::Kind::Item || !item.client) return;
    if (item.create) {
        const TypeDef* def = scene_.typeOf(item.client, item.typeId);
        if (!def) return;
        if (useDialog) createWithPrompt({item.client, *def}, containerKey, pos, dialogParent);
        else sendCreateRequest(item.client, idForTarget(containerKey), item.typeId, "Debug", pos);
    } else if (!item.entry.id.isEmpty()) {
        item.client->send({{"event", "background_menu"}, {"container_id", idForTarget(containerKey)}, {"id", item.entry.id},
                           {"x", pos.x()}, {"y", pos.y()}});
    }
}
