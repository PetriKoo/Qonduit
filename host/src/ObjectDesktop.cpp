#include "ObjectDesktopInternal.h"

// --- ObjectDesktop -----------------------------------------------------------------------------

ObjectDesktop::ObjectDesktop(Shell* shell, const QString& specDir, const QString& cacheDir, QObject* parent)
    : QObject(parent), shell_(shell), specDir_(specDir), cacheDir_(cacheDir) {
    // The icon cache is cleared before the panes are updated (connected first)
    connect(&Theme::instance(), &Theme::changed, this, [this] { iconCache_.clear(); });
    rootPane_ = new ItemPane(this, Scene::rootKey(), /*onDark=*/true, nullptr);
    connect(&ShellQml::instance(), &ShellQml::changed, this, [this](const QString& target) {   // the module's QML changed or disappeared
        if (target != "iconpane") return;
        for (ItemPane* p : allPanes()) { p->applyQml(); p->scheduleQml(); }
    });
}

void ObjectDesktop::notify(const QString& text) { shell_->notify(text); }

bool ObjectDesktop::defineType(ClientConnection* client, const QJsonObject& m, QString* code, QString* error) {
    TypeDef def;
    def.id = m.value("type").toString();
    if (!validId(def.id)) { *code = "bad_type"; *error = "type is missing"; return false; }
    def.label = m.value("label").toString(def.id);
    def.icon = m.value("icon").toString();
    def.container = m.value("container").toBool();
    def.creatable = m.value("creatable").toBool();
    def.acceptsFiles = m.value("accepts_files").toBool();
    for (const QJsonValue& v : m.value("accepts").toArray()) def.accepts << v.toString();
    if (m.contains("menu")) {
        def.menu = Menus::parse(m.value("menu"), error);
        if (!error->isEmpty()) { *code = "bad_menu"; *error = "menu: " + *error; return false; }
        def.hasMenu = true;
    }
    if (m.contains("background_menu")) {
        def.backgroundMenu = Menus::parse(m.value("background_menu"), error);
        if (!error->isEmpty()) { *code = "bad_menu"; *error = "background_menu: " + *error; return false; }
        for (const MenuEntry& e : std::as_const(def.backgroundMenu)) {
            if (e.kind == MenuEntry::Kind::Submenu) { *code = "bad_menu"; *error = "background_menu: submenus are not supported"; return false; }
        }
    }
    scene_.defineType(client, def);
    return true;
}


bool ObjectDesktop::addItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error) {
    std::optional<QPoint> pos;
    if (m.contains("x") && m.contains("y")) pos = QPoint(m.value("x").toInt(), m.value("y").toInt());
    if (m.contains("icon") && (!m.value("icon").isString() || !validIconRef(m.value("icon").toString()))) {
        *code = "bad_item";
        *error = "icon: an icon name (letters, digits, dot, underscore, hyphen; at most 64 characters, no path), theme:<name> or path:/path";
        return false;
    }
    if (!scene_.addItem(client, m.value("item_id").toString(), m.value("parent_id").toString(), m.value("type").toString(),
                        m.value("name").toString(), pos, code, error, m.value("icon").toString())) return false;
    if (m.contains("tooltip")) scene_.setTooltip(client, m.value("item_id").toString(), m.value("tooltip").toString().left(500));
    if (m.value("hidden").toBool()) scene_.setHidden(client, m.value("item_id").toString(), true);
    return true;
}

bool ObjectDesktop::removeItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error) {
    return scene_.removeItem(client, m.value("item_id").toString(), code, error);
}

bool ObjectDesktop::moveItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error) {
    std::optional<QPoint> pos;
    if (m.contains("x") && m.contains("y")) pos = QPoint(m.value("x").toInt(), m.value("y").toInt());
    return scene_.moveItem(client, m.value("item_id").toString(), m.value("parent_id").toString(), pos,
                           m.contains("parent_id"), code, error);
}

bool ObjectDesktop::arrangeItems(ClientConnection* client, const QJsonObject& m, QString* code, QString* error) {
    QStringList ids;
    if (!m.value("ids").isArray()) { *code = "bad_request"; *error = "ids: must be a list of object ids"; return false; }
    for (const QJsonValue& v : m.value("ids").toArray()) ids << v.toString();
    return scene_.arrange(client, m.value("parent_id").toString(Scene::rootKey()), ids, m.value("auto").toBool(), code, error);
}

void ObjectDesktop::requestZoom(int direction) {
    for (ClientConnection* c : scene_.typeOwners()) c->send({{"event", "icon_zoom"}, {"direction", direction}});
}

bool ObjectDesktop::updateItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error) {
    if (m.contains("icon") && (!m.value("icon").isString() || !validIconRef(m.value("icon").toString()))) {
        *code = "bad_item";
        *error = "icon: an icon name (letters, digits, dot, underscore, hyphen; at most 64 characters, no path), theme:<name> or path:/path";
        return false;
    }
    return scene_.updateItem(client, m.value("item_id").toString(), m, code, error);
}

void ObjectDesktop::clientGone(ClientConnection* client) {
    // The module's pending drops are invalidated
    for (auto it = pending_.begin(); it != pending_.end();) {
        const SceneItem* i = scene_.find(it->itemKey);
        if (!i || i->owner == client) {
            delete it->timer;
            it = pending_.erase(it);
        } else {
            ++it;
        }
    }
    removeMonitorDesktops(client);
    scene_.removeAllOf(client);
    customIcons_.remove(client);   // the module's icons go away with it
    iconCache_.clear();
    desktopMenus_.removeIf([client](const auto& p) { return p.first == client; });
    if (desktopFilesOwner_ == client) desktopFilesOwner_ = nullptr;
}

QString ObjectDesktop::idForTarget(const QString& key) const {
    if (key == Scene::rootKey()) return key;
    const SceneItem* i = scene_.find(key);
    return i ? i->id : QString();
}

void ObjectDesktop::closeWindowOf(const QString& key) {
    if (auto sub = windows_.take(key)) sub->close();
}

void ObjectDesktop::openItem(const QString& key) {
    const SceneItem* item = scene_.find(key);
    if (!item) return;
    const TypeDef* t = scene_.typeOfItem(*item);
    if (t && t->container) {
        item->owner->send({{"event", "container_open"}, {"item_id", item->id}});   // only now can the module fill the container (e.g. a folder's contents)
        if (FrameWindow* existing = windows_.value(key)) {   // the same container does not open twice
            existing->showNormal();
            existing->show();
            shell_->frames()->activate(existing);
            return;
        }
        auto* view = new ContainerView(this, key);
        FrameWindow* sub = shell_->addWindow(view, item->name, QSize(640, 360));
        windows_.insert(key, sub);
        connect(&scene_, &Scene::itemRemoved, sub, [this, key](const QString& removed) { if (removed == key) closeWindowOf(key); });
        connect(&scene_, &Scene::itemChanged, sub, [this, key, sub](const QString& changed) {
            if (changed != key) return;
            if (const SceneItem* i = scene_.find(key)) sub->setWindowTitle(i->name);
        });
    } else {
        item->owner->send({{"event", "item_open"}, {"item_id", item->id}});
    }
}

void ObjectDesktop::requestDrop(const QString& itemKey, const QString& targetKey, const QPoint& pos, bool copy) {
    requestDrop(QList<DropItem>{{itemKey, pos}}, targetKey, copy);
}

void ObjectDesktop::requestDrop(const QList<DropItem>& items, const QString& targetKey, bool copy) {
    if (items.isEmpty()) return;
    for (const DropItem& di : items) {
        if (!scene_.find(di.key)) return;
        if (!scene_.accepts(targetKey, di.key)) {   // even one unacceptable object rejects the whole drop
            const SceneItem* target = scene_.find(targetKey);
            notify(target ? uiFormat("notice.drop_rejected", {{"name", target->name}}) : uiText("notice.drop_invalid"));
            return;
        }
    }
    // An event grouped by owner; the primary object's owner first
    QList<ClientConnection*> owners;
    for (const DropItem& di : items) {
        ClientConnection* o = scene_.find(di.key)->owner;
        if (!owners.contains(o)) owners << o;
    }
    for (ClientConnection* owner : std::as_const(owners)) {
        QJsonArray list;
        const DropItem* first = nullptr;
        for (const DropItem& di : items) {
            const SceneItem* item = scene_.find(di.key);
            if (item->owner != owner) continue;
            if (!first) first = &di;
            list.append(QJsonObject{{"item_id", item->id}, {"x", di.pos.x()}, {"y", di.pos.y()}});
        }
        const int dropId = nextDrop_++;
        auto* timer = new QTimer(this);
        timer->setSingleShot(true);
        connect(timer, &QTimer::timeout, this, [this, dropId] {
            if (pending_.take(dropId).timer) notify(uiText("notice.drop_timeout"));
        });
        timer->start(Theme::instance().timing("drop_timeout"));
        pending_.insert(dropId, {first->key, timer});
        owner->send({{"event", "item_drop"}, {"drop_id", dropId}, {"item_id", scene_.find(first->key)->id},
                     {"target_id", idForTarget(targetKey)}, {"x", first->pos.x()}, {"y", first->pos.y()}, {"copy", copy}, {"items", list}});
    }
}

void ObjectDesktop::dropResult(ClientConnection* client, const QJsonObject& m) {
    const int dropId = m.value("drop_id").toInt(-1);
    auto it = pending_.find(dropId);
    if (it == pending_.end()) return;
    const SceneItem* i = scene_.find(it->itemKey);
    if (i && i->owner != client) return;   // only the owner answers
    delete it->timer;
    pending_.erase(it);
    // An accepted drop shows already as state changes; a rejected one leaves everything as it was
}

void ObjectDesktop::requestDelete(const QString& key) { requestDelete(QStringList{key}); }

// Removing several objects: one request (`items`) per owner, so the module asks for confirmation once
void ObjectDesktop::requestDelete(const QStringList& keys) {
    QList<ClientConnection*> owners;
    for (const QString& k : keys) if (const SceneItem* i = scene_.find(k)) if (!owners.contains(i->owner)) owners << i->owner;
    for (ClientConnection* owner : std::as_const(owners)) {
        QJsonArray ids;
        for (const QString& k : keys) if (const SceneItem* i = scene_.find(k)) if (i->owner == owner) ids.append(i->id);
        owner->send({{"event", "item_delete_request"}, {"item_id", ids.first()}, {"items", ids}});
    }
}

void ObjectDesktop::requestClipboard(const QString& op, const QStringList& keys, const QString& containerKey) {
    if (op == "paste") {
        ClientConnection* owner = nullptr;
        QString id = Scene::rootKey();
        if (containerKey == Scene::rootKey()) {
            owner = desktopFilesOwner_;
        } else if (const SceneItem* item = scene_.find(containerKey)) {
            owner = item->owner;
            id = item->id;
        }
        if (owner) owner->send({{"event", "clipboard_request"}, {"op", "paste"}, {"container_id", id}});
        return;
    }
    QList<ClientConnection*> owners;
    for (const QString& k : keys) if (const SceneItem* i = scene_.find(k)) if (!owners.contains(i->owner)) owners << i->owner;
    for (ClientConnection* owner : std::as_const(owners)) {
        QJsonArray ids;
        for (const QString& k : keys) if (const SceneItem* i = scene_.find(k)) if (i->owner == owner) ids.append(i->id);
        owner->send({{"event", "clipboard_request"}, {"op", op}, {"items", ids}});
    }
}

bool ObjectDesktop::acceptsFiles(const QString& key) const {
    const SceneItem* item = scene_.find(key);
    const TypeDef* t = item ? scene_.typeOfItem(*item) : nullptr;
    return t && t->acceptsFiles;
}

bool ObjectDesktop::acceptsBackgroundFiles(const QString& containerKey) const {
    if (containerKey == Scene::rootKey()) return desktopFilesOwner_ != nullptr;
    return acceptsFiles(containerKey);
}

void ObjectDesktop::sendBackgroundFilesDropped(const QString& containerKey, const QStringList& paths, const QPoint& pos) {
    if (paths.isEmpty()) return;
    ClientConnection* owner = nullptr;
    QString id = Scene::rootKey();
    if (containerKey == Scene::rootKey()) {
        owner = desktopFilesOwner_;
    } else if (const SceneItem* item = scene_.find(containerKey)) {
        owner = item->owner;
        id = item->id;
    }
    if (owner) owner->send({{"event", "background_files_dropped"}, {"container_id", id}, {"files", QJsonArray::fromStringList(paths)}, {"x", pos.x()}, {"y", pos.y()}});
}

bool ObjectDesktop::hasDesktopFilesOwner(ClientConnection* client) const { return desktopFilesOwner_ == client; }

void ObjectDesktop::setDesktopFilesOwner(ClientConnection* client, bool on) {
    if (on) desktopFilesOwner_ = client;
    else if (desktopFilesOwner_ == client) desktopFilesOwner_ = nullptr;
}

void ObjectDesktop::sendFilesDropped(const QString& key, const QStringList& paths) {
    const SceneItem* item = scene_.find(key);
    if (!item || paths.isEmpty()) return;
    item->owner->send({{"event", "item_files_dropped"}, {"item_id", item->id}, {"files", QJsonArray::fromStringList(paths)}});
}

void ObjectDesktop::requestRename(const QString& key, const QString& name) {
    const SceneItem* item = scene_.find(key);
    if (item) item->owner->send({{"event", "item_rename_request"}, {"item_id", item->id}, {"name", name}});
}

QmlView* ObjectDesktop::renameView() const {
    for (ItemPane* p : allPanes()) if (QmlView* v = p->renameView()) return v;
    return nullptr;
}

void ObjectDesktop::beginRename(const QString& key) {
    const SceneItem* item = scene_.find(key);
    if (!item) return;
    if (ItemPane* pane = paneFor(item->parentKey)) pane->beginRename(key);
}

ItemPane* ObjectDesktop::paneFor(const QString& containerKey) const {
    if (containerKey == Scene::rootKey()) return rootPane_;
    for (const MonitorDesktop& m : monitorDesktops_) if (m.containerKey == containerKey && m.pane) return m.pane;
    FrameWindow* sub = windows_.value(containerKey);
    return sub ? sub->findChild<ItemPane*>() : nullptr;
}

QList<Creatable> ObjectDesktop::creatableIn(const QString& containerKey) const {
    QList<Creatable> list;
    if (containerKey == Scene::rootKey()) {
        for (ClientConnection* c : scene_.typeOwners()) {
            for (const TypeDef& t : scene_.typesOf(c)) if (t.creatable) list.append({c, t});
        }
        return list;
    }
    const SceneItem* cont = scene_.find(containerKey);
    const TypeDef* ct = cont ? scene_.typeOfItem(*cont) : nullptr;
    if (!ct || !ct->container) return list;
    for (const TypeDef& t : scene_.typesOf(cont->owner)) {
        if (t.creatable && (ct->accepts.isEmpty() || ct->accepts.contains(t.id))) list.append({cont->owner, t});
    }
    return list;
}

QString ObjectDesktop::renameQml() const { return ShellQml::instance().source("rename"); }
QVariantMap ObjectDesktop::renameData() const { return ShellQml::instance().data("rename"); }
QString ObjectDesktop::iconPaneQml() const { return ShellQml::instance().source("iconpane"); }
QVariantMap ObjectDesktop::iconPaneData() const { return ShellQml::instance().data("iconpane"); }

QList<ItemPane*> ObjectDesktop::allPanes() const {
    QList<ItemPane*> panes{rootPane_};
    for (const QString& k : openContainers()) if (ItemPane* p = paneFor(k)) panes << p;
    for (const MonitorDesktop& m : monitorDesktops_) if (m.pane) panes << m.pane;
    return panes;
}

bool ObjectDesktop::setMonitorDesktop(ClientConnection* client, const QString& monitor, const QString& containerId, QString* code, QString* error) {
    if (!validId(monitor)) { *code = "bad_request"; *error = "monitor: the display's name is missing"; return false; }
    const auto it = monitorDesktops_.constFind(monitor);
    if (it != monitorDesktops_.constEnd() && it->owner != client) { *code = "not_allowed"; *error = "the display's desktop belongs to another module"; return false; }
    if (it != monitorDesktops_.constEnd()) {   // remove the old one
        shell_->desktop()->setMonitorPane(monitor, nullptr);
        delete it->pane.data();
        monitorDesktops_.remove(monitor);
    }
    if (containerId.isEmpty()) return true;
    const SceneItem* item = scene_.findById(client, containerId);
    const TypeDef* t = item ? scene_.typeOfItem(*item) : nullptr;
    if (!item || !t || !t->container) { *code = "not_found"; *error = "container not found: " + containerId; return false; }
    MonitorDesktop md;
    md.owner = client;
    md.containerKey = item->key;
    md.pane = new ItemPane(this, item->key, /*onDark=*/true, nullptr);
    monitorDesktops_.insert(monitor, md);
    shell_->desktop()->setMonitorPane(monitor, md.pane);
    const QString key = item->key;
    connect(&scene_, &Scene::itemRemoved, md.pane, [this, monitor, key](const QString& removed) {   // the container went away: the display's desktop becomes empty
        if (removed != key) return;
        shell_->desktop()->setMonitorPane(monitor, nullptr);
        if (auto m = monitorDesktops_.take(monitor); m.pane) m.pane->deleteLater();
    });
    return true;
}

void ObjectDesktop::removeMonitorDesktops(ClientConnection* client) {
    for (auto it = monitorDesktops_.begin(); it != monitorDesktops_.end();) {
        if (it->owner != client) { ++it; continue; }
        shell_->desktop()->setMonitorPane(it.key(), nullptr);
        delete it->pane.data();
        it = monitorDesktops_.erase(it);
    }
}

QJsonObject ObjectDesktop::debugScene() const {
    QJsonArray items;
    for (ClientConnection* c : scene_.typeOwners()) {
        for (const SceneItem& i : scene_.itemsOf(c)) {
            QJsonObject o{{"client_id", c->clientId()}, {"item_id", i.id}, {"type", i.type}, {"name", i.name},
                          {"parent_id", i.parentKey == Scene::rootKey() ? Scene::rootKey() : scene_.find(i.parentKey)->id},
                          {"status", i.status}, {"icon", i.icon}, {"icon_source", iconSource(i)}};
            if (i.hasPos) { o.insert("x", i.pos.x()); o.insert("y", i.pos.y()); }
            items.append(o);
        }
    }
    QJsonArray open;
    for (const QString& k : openContainers()) if (const SceneItem* i = scene_.find(k)) open.append(i->id);
    QJsonArray editors;   // the icons whose name is being edited right now
    for (ItemPane* p : allPanes()) if (const SceneItem* i = scene_.find(p->renamingKey())) editors.append(i->id);
    QJsonObject order;   // the order of the containers' children (layout order): the container's id -> the objects' ids
    auto addOrder = [&](const QString& parentKey, const QString& name) {
        QJsonArray ids;
        for (const QString& k : scene_.children(parentKey)) if (const SceneItem* i = scene_.find(k)) ids.append(i->id);
        if (!ids.isEmpty()) order.insert(name, ids);
    };
    addOrder(Scene::rootKey(), "desktop");
    for (ClientConnection* c : scene_.typeOwners()) for (const SceneItem& i : scene_.itemsOf(c)) addOrder(i.key, i.id);
    return {{"event", "debug_scene"}, {"items", items}, {"open_containers", open}, {"rename_editors", editors}, {"order", order}};
}

QStringList ObjectDesktop::openContainers() const {
    QStringList keys;
    for (auto it = windows_.begin(); it != windows_.end(); ++it) if (it.value()) keys << it.key();
    return keys;
}
