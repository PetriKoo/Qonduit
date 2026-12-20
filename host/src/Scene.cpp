#include "ObjectDesktopInternal.h"

// --- Scene -------------------------------------------------------------------------------------

QString Scene::makeKey(ClientConnection* client, const QString& id) {
    return QString::number(client->clientId()) + ":" + id;
}

void Scene::defineType(ClientConnection* client, const TypeDef& def) { types_[client].insert(def.id, def); }

const TypeDef* Scene::typeOf(ClientConnection* client, const QString& typeId) const {
    auto it = types_.constFind(client);
    if (it == types_.constEnd()) return nullptr;
    auto t = it->constFind(typeId);
    return t == it->constEnd() ? nullptr : &t.value();
}

const TypeDef* Scene::typeOfItem(const SceneItem& item) const { return typeOf(item.owner, item.type); }

QList<TypeDef> Scene::typesOf(ClientConnection* client) const { return types_.value(client).values(); }

const SceneItem* Scene::find(const QString& key) const {
    auto it = items_.constFind(key);
    return it == items_.constEnd() ? nullptr : &it.value();
}

const SceneItem* Scene::findById(ClientConnection* client, const QString& id) const { return find(makeKey(client, id)); }

QStringList Scene::children(const QString& parentKey) const {
    auto it = order_.find(parentKey);
    if (it == order_.end()) return {};
    QList<OrderEntry>& entries = it.value();
    QStringList keys;
    keys.reserve(entries.size());
    bool stale = false;
    for (const OrderEntry& e : std::as_const(entries)) {
        auto item = items_.constFind(e.key);
        if (item != items_.constEnd() && item->parentKey == parentKey && item->seq == e.seq) keys << e.key;
        else stale = true;
    }
    if (stale) {   // the removed and moved ones are cleaned away, so the list does not grow without bound
        QList<OrderEntry> clean;
        clean.reserve(keys.size());
        for (const QString& k : keys) clean.append({k, items_.value(k).seq});
        entries = clean;
    }
    return keys;
}

int Scene::itemCount(ClientConnection* client) const { return counts_.value(client); }

QList<SceneItem> Scene::itemsOf(ClientConnection* client) const {
    QList<SceneItem> list;
    for (const SceneItem& i : items_) if (i.owner == client) list << i;
    return list;
}

bool Scene::resolveParent(ClientConnection* client, const QString& parentId, QString* parentKey, QString* code, QString* error) const {
    if (parentId.isEmpty() || parentId == rootKey()) {
        *parentKey = rootKey();
        return true;
    }
    const SceneItem* parent = findById(client, parentId);
    if (!parent) { *code = "not_found"; *error = "parent not found: " + parentId; return false; }
    const TypeDef* t = typeOfItem(*parent);
    if (!t || !t->container) { *code = "not_container"; *error = "the parent is not a container: " + parentId; return false; }
    *parentKey = parent->key;
    return true;
}

bool Scene::addItem(ClientConnection* client, const QString& id, const QString& parentId, const QString& type,
                    const QString& name, std::optional<QPoint> pos, QString* code, QString* error, const QString& icon) {
    if (!validId(id)) { *code = "bad_item"; *error = "item_id is missing or too long"; return false; }
    const QString key = makeKey(client, id);
    if (items_.contains(key)) { *code = "duplicate_item"; *error = "the object already exists: " + id; return false; }
    if (!typeOf(client, type)) { *code = "bad_type"; *error = "unknown type: " + type; return false; }
    if (itemCount(client) >= kMaxItemsPerClient) { *code = "bad_item"; *error = "too many objects"; return false; }
    QString parentKey;
    if (!resolveParent(client, parentId, &parentKey, code, error)) return false;

    SceneItem item;
    item.key = key;
    item.id = id;
    item.parentKey = parentKey;
    item.type = type;
    item.name = name;
    item.icon = icon;
    item.owner = client;
    if (pos) { item.hasPos = true; item.pos = *pos; }
    item.seq = nextSeq_++;
    items_.insert(key, item);
    order_[parentKey].append({key, item.seq});
    ++counts_[client];
    emit childrenChanged(parentKey);
    return true;
}

void Scene::removeRecursive(const QString& key) {
    const QStringList kids = children(key);
    for (const QString& k : kids) removeRecursive(k);
    order_.remove(key);
    emit itemRemoved(key);
    auto it = items_.find(key);
    if (it == items_.end()) return;
    const QString parentKey = it->parentKey;
    if (ClientConnection* owner = it->owner) {
        if (--counts_[owner] <= 0) counts_.remove(owner);
    }
    items_.erase(it);   // the parent's order entry becomes invalid by itself (children() cleans it)
    emit childrenChanged(parentKey);
}

bool Scene::removeItem(ClientConnection* client, const QString& id, QString* code, QString* error) {
    const SceneItem* item = findById(client, id);
    if (!item) { *code = "not_found"; *error = "object not found: " + id; return false; }
    removeRecursive(item->key);
    return true;
}

bool Scene::isSelfOrDescendant(const QString& ancestorKey, const QString& key) const {
    for (QString cur = key; !cur.isEmpty() && cur != rootKey();) {
        if (cur == ancestorKey) return true;
        const SceneItem* i = find(cur);
        if (!i) return false;
        cur = i->parentKey;
    }
    return false;
}

bool Scene::moveItem(ClientConnection* client, const QString& id, const QString& parentId, std::optional<QPoint> pos,
                     bool changeParent, QString* code, QString* error) {
    const SceneItem* item = findById(client, id);
    if (!item) { *code = "not_found"; *error = "object not found: " + id; return false; }
    const QString key = item->key;
    const QString oldParent = item->parentKey;
    QString newParent = oldParent;
    if (changeParent && !resolveParent(client, parentId, &newParent, code, error)) return false;
    if (newParent != Scene::rootKey() && isSelfOrDescendant(key, newParent)) {
        *code = "forbidden";
        *error = "a container cannot be moved inside itself";
        return false;
    }
    SceneItem& it = items_[key];
    if (pos) { it.hasPos = true; it.pos = *pos; }
    else if (changeParent && newParent != oldParent) it.hasPos = false;   // the new position is automatic unless given
    if (newParent != oldParent) {
        it.seq = nextSeq_++;   // the old order entry becomes invalid, a new one is added
        order_[newParent].append({key, it.seq});
        it.parentKey = newParent;
        emit childrenChanged(oldParent);
    }
    emit childrenChanged(newParent);
    return true;
}

bool Scene::arrange(ClientConnection* client, const QString& parentId, const QStringList& ids, bool autoLayout, QString* code, QString* error) {
    QString parent;
    if (!resolveParent(client, parentId, &parent, code, error)) return false;
    QList<QString> keys;
    for (const QString& id : ids) {
        const SceneItem* item = findById(client, id);
        if (!item) { *code = "not_found"; *error = "object not found: " + id; return false; }
        if (item->parentKey != parent) { *code = "bad_request"; *error = "the object is not in this container: " + id; return false; }
        keys << item->key;
    }
    for (const QString& key : std::as_const(keys)) {   // a new order entry moves the object to the end of the queue: the given order ends up last
        SceneItem& it = items_[key];
        it.seq = nextSeq_++;
        order_[parent].append({key, it.seq});
        if (autoLayout) it.hasPos = false;
    }
    if (autoLayout) {   // the rest of the objects (not in the list) lose their positions too
        for (const QString& k : children(parent)) {
            SceneItem& it = items_[k];
            if (it.owner == client) it.hasPos = false;
        }
    }
    emit childrenChanged(parent);
    return true;
}

void Scene::setTooltip(ClientConnection* client, const QString& id, const QString& text) {
    const SceneItem* item = findById(client, id);
    if (!item) return;
    items_[item->key].tooltip = text;
    emit itemChanged(item->key);
}

void Scene::setHidden(ClientConnection* client, const QString& id, bool hidden) {
    const SceneItem* item = findById(client, id);
    if (!item || item->hidden == hidden) return;
    items_[item->key].hidden = hidden;
    emit childrenChanged(item->parentKey);
}

bool Scene::updateItem(ClientConnection* client, const QString& id, const QJsonObject& changes, QString* code, QString* error) {
    const SceneItem* item = findById(client, id);
    if (!item) { *code = "not_found"; *error = "object not found: " + id; return false; }
    SceneItem& it = items_[item->key];
    if (changes.contains("name")) it.name = changes.value("name").toString();
    if (changes.contains("status")) it.status = changes.value("status").toString();
    if (changes.contains("icon")) it.icon = changes.value("icon").toString();
    if (changes.contains("tooltip")) it.tooltip = changes.value("tooltip").toString().left(500);
    emit itemChanged(it.key);
    if (changes.contains("hidden")) setHidden(client, id, changes.value("hidden").toBool());
    return true;
}

void Scene::removeAllOf(ClientConnection* client) {
    // The top-level objects are removed (with their subtrees); the types at the end
    const auto mine = itemsOf(client);
    for (const SceneItem& i : mine) {
        if (items_.contains(i.key)) removeRecursive(i.key);
    }
    types_.remove(client);
    counts_.remove(client);
}

bool Scene::accepts(const QString& containerKey, const QString& itemKey) const {
    const SceneItem* item = find(itemKey);
    if (!item) return false;
    if (containerKey == rootKey()) return true;
    const SceneItem* cont = find(containerKey);
    if (!cont || cont->owner != item->owner) return false;
    const TypeDef* ct = typeOfItem(*cont);
    if (!ct || !ct->container) return false;
    if (isSelfOrDescendant(itemKey, containerKey)) return false;   // not into itself or its own content
    return ct->accepts.isEmpty() || ct->accepts.contains(item->type);
}
