#include "ServerInternal.h"
#include <QElapsedTimer>

void ClientConnection::debugPane(DebugCtx& cx) {
    ClientConnection* tc = cx.tc;
    ObjectDesktop* od = cx.od;
    const QString& action = cx.action;
    const QJsonObject& m = cx.m;
    auto keyOf = [&](const QString& id) { return cx.keyOf(id); };
    auto qmlTarget = [&](const QJsonObject& msg) { return cx.qmlTarget(msg); };
    auto targetWidget = [&]() { return cx.targetWidget(); };
    (void)tc; (void)od; (void)keyOf; (void)qmlTarget; (void)targetWidget;

    if (action == "debug_drop") {
        cx.handled = true;
        if (m.value("items").isArray()) {   // a drop of several objects: [{item_id, x, y}, ...]
            QList<DropItem> items;
            for (const QJsonValue& v : m.value("items").toArray()) {
                const QJsonObject o = v.toObject();
                items.append({keyOf(o.value("item_id").toString()), QPoint(o.value("x").toInt(), o.value("y").toInt())});
            }
            od->requestDrop(items, keyOf(m.value("target_id").toString()), m.value("copy").toBool());
        } else {
            od->requestDrop(keyOf(m.value("item_id").toString()), keyOf(m.value("target_id").toString()),
                            QPoint(m.value("x").toInt(), m.value("y").toInt()), m.value("copy").toBool());
        }
    } else if (action == "debug_drop_files") {
        cx.handled = true;
        // Simulates dropping files from a file manager on an icon (the same route as a real drop): item_id, files; the window of the icon's container must be open
        const SceneItem* target = od->scene()->find(keyOf(m.value("item_id").toString()));
        ItemPane* pane = od->paneFor(m.contains("container_id") ? keyOf(m.value("container_id").toString()) : (target ? target->parentKey : QString()));
        const bool background = m.value("background").toBool();   // a drop on the pane's background (container_id, default the desktop)
        if (background) pane = od->paneFor(keyOf(m.value("container_id").toString("desktop")));
        QWidget* icon = background ? static_cast<QWidget*>(pane) : (pane && target ? pane->debugIcon(target->key) : nullptr);
        if (!icon) { sendError("not_found", "icon or pane not found", m); return; }
        QList<QUrl> urls;
        for (const QJsonValue& f : m.value("files").toArray()) urls << QUrl::fromLocalFile(f.toString());
        if (m.value("remote").toBool()) urls << QUrl("http://example.com/x.png");   // a non-local address: not accepted
        QMimeData mime;
        mime.setUrls(urls);
        const QPoint pos(10, 10);
        QDragEnterEvent enter(pos, Qt::CopyAction, &mime, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(icon, &enter);
        const bool accepted = enter.isAccepted();
        if (m.value("leave").toBool()) {   // only leaving (testing the highlight: hold ... leave)
            QDragLeaveEvent leave;
            QApplication::sendEvent(icon, &leave);
        } else if (accepted && m.value("hold").toBool()) {
            // kept over the icon without dropping: the highlight stays visible
        } else if (accepted) {
            QDropEvent drop(pos, Qt::CopyAction, &mime, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(icon, &drop);
        } else {
            QDragLeaveEvent leave;
            QApplication::sendEvent(icon, &leave);
        }
        send({{"event", "debug_file_drop"}, {"accepted", accepted}});
    } else if (action == "debug_tooltip") {
        cx.handled = true;
        // A tooltip for an icon (item_id) or hiding it (hide): the same route as the mouse lingering over the icon
        if (m.value("hide").toBool()) { od->hideTooltip(); return; }
        const SceneItem* target = od->scene()->find(keyOf(m.value("item_id").toString()));
        ItemPane* pane = target ? od->paneFor(target->parentKey) : nullptr;
        QWidget* icon = pane ? pane->debugIcon(target->key) : nullptr;
        if (!icon) { sendError("not_found", "icon not found", m); return; }
        QHelpEvent he(QEvent::ToolTip, QPoint(20, 20), icon->mapToGlobal(QPoint(20, 20)));
        QApplication::sendEvent(icon, &he);
    } else if (action == "debug_wheel") {
        cx.handled = true;
        // The mouse wheel on a pane: container_id, delta (120 = one step up), ctrl
        ItemPane* pane = od->paneFor(keyOf(m.value("container_id").toString("desktop")));
        if (!pane) { sendError("not_found", "pane not found", m); return; }
        const QPointF pos(50, 50);
        QWheelEvent ev(pos, pane->mapToGlobal(pos), QPoint(), QPoint(0, m.value("delta").toInt(120)), Qt::NoButton,
                       m.value("ctrl").toBool() ? Qt::ControlModifier : Qt::NoModifier, Qt::NoScrollPhase, false);
        QApplication::sendEvent(pane, &ev);
    } else if (action == "debug_scrollbar") {
        cx.handled = true;
        ItemPane* pane = od->paneFor(keyOf(m.value("container_id").toString("desktop")));
        if (!pane) { sendError("not_found", "pane not found", m); return; }
        pane->debugScrollbar(m.value("hover").toBool(), m.value("pressed").toBool());
    } else if (action == "debug_drop_state") {
        cx.handled = true;
        // The pane's drop state (highlight): container_id, state = none | accept | deny
        ItemPane* pane = od->paneFor(keyOf(m.value("container_id").toString("desktop")));
        if (!pane) { sendError("not_found", "pane not found", m); return; }
        const QString st = m.value("state").toString();
        pane->setDropState(st == "accept" ? ItemPane::DropState::Accept : st == "deny" ? ItemPane::DropState::Deny : ItemPane::DropState::None);
    } else if (action == "debug_pane_info" || action == "debug_scroll") {
        cx.handled = true;
        // The state of virtualization: objects in total, icon widgets (only the visible ones), scrolling and the content's height
        ItemPane* pane = od->paneFor(keyOf(m.value("container_id").toString("desktop")));
        if (!pane) { sendError("not_found", "pane not found (the container's window is not open)", m); return; }
        if (action == "debug_scroll") pane->scrollTo(m.value("y").toInt());
        pane->ensureVisible(QString());   // makes sure the layout is up to date
        send({{"event", "debug_pane_info"}, {"total", pane->totalItems()}, {"visible_icons", pane->visibleIcons()}, {"scroll_y", pane->scrollY()},
              {"content_height", pane->contentHeight()}, {"view_height", pane->height()}, {"view_width", pane->width()}});
    } else if (action == "debug_rename") {
        cx.handled = true;
        od->requestRename(keyOf(m.value("item_id").toString()), m.value("name").toString());
    } else if (action == "debug_rename_edit") {
        cx.handled = true;
        // Renaming at the icon: text = the typed text, finish = enter | escape | blur
        const QString key = keyOf(m.value("item_id").toString());
        const SceneItem* item = od->scene()->find(key);
        ItemPane* pane = item ? od->paneFor(item->parentKey) : nullptr;
        QWidget* editor = pane ? pane->beginRename(key) : nullptr;
        if (!editor) { sendError("not_found", "the object's pane not found", m); return; }
        const QString how = m.value("finish").toString("enter");
        const QString text = m.value("text").toString();
        QPointer<QWidget> guard(editor);
        if (qobject_cast<QmlView*>(editor)) {   // the QML view initializes during the first paint: let it finish before the key
            QElapsedTimer t;
            t.start();
            while (guard && t.elapsed() < 150) QApplication::processEvents(QEventLoop::AllEvents, 20);
            if (!guard) return;
        }
        auto press = [editor](int k) { QKeyEvent ev(QEvent::KeyPress, k, Qt::NoModifier); QApplication::sendEvent(editor, &ev); };
        if (auto* view = qobject_cast<QmlView*>(editor)) {   // the QML editor: the text into the field, finishing with a key or by losing the focus
            if (QObject* field = view->findObject("field")) field->setProperty("text", text);
            if (how == "enter") press(Qt::Key_Return);
            else if (how == "escape") press(Qt::Key_Escape);
            else if (how == "blur") { QFocusEvent out(QEvent::FocusOut, Qt::OtherFocusReason); QApplication::sendEvent(view, &out); }
        } else if (auto* edit = qobject_cast<QLineEdit*>(editor)) {
            edit->setText(text);
            if (how == "enter") press(Qt::Key_Return);
            else if (how == "escape") press(Qt::Key_Escape);
            else if (how == "blur") { edit->clearFocus(); emit edit->editingFinished(); }
        }
    } else if (action == "debug_mouse") {
        cx.handled = true;
        // A mouse event for an icon (item_id; x,y in the icon's coordinates) or a pane (container_id; x,y in the pane's coordinates)
        ItemPane* pane = od->paneFor(keyOf(m.value("container_id").toString("desktop")));
        QWidget* target = pane;
        if (pane && m.contains("item_id")) target = pane->debugIcon(keyOf(m.value("item_id").toString()));
        if (!target) { sendError("not_found", "icon or pane not found", m); return; }
        const QString kind = m.value("type").toString();
        const QPointF local(m.value("x").toInt(), m.value("y").toInt());
        const QPointF global = target->mapToGlobal(local.toPoint());
        const QEvent::Type type = kind == "press" ? QEvent::MouseButtonPress : kind == "release" ? QEvent::MouseButtonRelease : QEvent::MouseMove;
        const Qt::MouseButtons buttons = type == QEvent::MouseButtonRelease ? Qt::NoButton : Qt::LeftButton;
        QMouseEvent ev(type, local, global, type == QEvent::MouseMove ? Qt::NoButton : Qt::LeftButton, buttons, Qt::NoModifier);
        QApplication::sendEvent(target, &ev);
    } else if (action == "debug_popup") {
        cx.handled = true;
        // The open popup menu (e.g. the long-press menu): the entries' texts; close = close it
        QJsonArray texts, popupRows;
        QWidget* popup = QApplication::activePopupWidget();
        if (auto* menu = qobject_cast<QMenu*>(popup)) for (QAction* a : menu->actions()) if (!a->isSeparator()) texts.append(a->text());
        if (QmlView* cm = od->contextMenuView(); cm && popup == cm) {   // QML menu: the visible rows (separators left out)
            QJsonArray rows;
            for (const QVariant& row : cm->rootProperty("flat").toList()) {
                const QVariantMap r = row.toMap();
                if (r.value("kind").toString() != "separator") texts.append(r.value("label").toString());
                QJsonObject ro{{"kind", r.value("kind").toString()}, {"label", r.value("label").toString()}, {"enabled", r.value("enabled").toBool()},
                               {"shortcut", r.value("shortcut").toString()}, {"check", r.value("check").toString()}, {"checked", r.value("checked").toBool()},
                               {"has_icon", !r.value("icon").toString().isEmpty()},
                               {"ref", r.value("ref").toInt()}, {"key", r.value("key").toString()}, {"depth", r.value("depth").toInt()}, {"open", r.value("open").toBool()}};   // ref: kohdan numero (item:<ref>), key: alivalikon tunnus (sub:<key>)
                rows.append(ro);
            }
            popupRows = rows;
        }
        const bool open = popup != nullptr;
        if (open && m.value("close").toBool()) popup->close();
        send({{"event", "debug_popup"}, {"open", open}, {"items", texts}, {"rows", popupRows}});
    } else if (action == "debug_select" || action == "debug_selection" || action == "debug_select_rect" || action == "debug_drop_selection" || action == "debug_pane_key") {
        cx.handled = true;
        // Testing the selection: the pane is the desktop ("desktop") or an open container window (the container's id)
        ItemPane* pane = od->paneFor(keyOf(m.value("container_id").toString("desktop")));
        if (!pane) { sendError("not_found", "pane not found (the container's window is not open)", m); return; }
        if (action == "debug_select") {
            QStringList keys;
            for (const QJsonValue& v : m.value("item_ids").toArray()) keys << keyOf(v.toString());
            if (m.value("additive").toBool()) for (const QString& k : pane->selection()) if (!keys.contains(k)) keys << k;
            pane->setSelection(keys);
        } else if (action == "debug_select_rect") {
            pane->selectInRect(QRect(m.value("x").toInt(), m.value("y").toInt(), m.value("width").toInt(), m.value("height").toInt()), m.value("additive").toBool());
        } else if (action == "debug_drop_selection") {
            pane->dropSelection(keyOf(m.value("item_id").toString()), keyOf(m.value("target_id").toString()),
                                QPoint(m.value("x").toInt(), m.value("y").toInt()), m.value("copy").toBool());
        } else if (action == "debug_pane_key") {
            static const QHash<QString, QPair<int, Qt::KeyboardModifiers>> keys{
                {"ctrl+a", {Qt::Key_A, Qt::ControlModifier}}, {"ctrl+c", {Qt::Key_C, Qt::ControlModifier}}, {"ctrl+x", {Qt::Key_X, Qt::ControlModifier}}, {"ctrl+v", {Qt::Key_V, Qt::ControlModifier}}, {"f2", {Qt::Key_F2, {}}}, {"escape", {Qt::Key_Escape, {}}}, {"delete", {Qt::Key_Delete, {}}}, {"return", {Qt::Key_Return, {}}},
                {"left", {Qt::Key_Left, {}}}, {"right", {Qt::Key_Right, {}}}, {"up", {Qt::Key_Up, {}}}, {"down", {Qt::Key_Down, {}}}, {"home", {Qt::Key_Home, {}}}, {"end", {Qt::Key_End, {}}},
                {"shift+left", {Qt::Key_Left, Qt::ShiftModifier}}, {"shift+right", {Qt::Key_Right, Qt::ShiftModifier}}, {"shift+up", {Qt::Key_Up, Qt::ShiftModifier}},
                {"shift+down", {Qt::Key_Down, Qt::ShiftModifier}}, {"shift+home", {Qt::Key_Home, Qt::ShiftModifier}}, {"shift+end", {Qt::Key_End, Qt::ShiftModifier}}};
            if (m.contains("text")) {   // typing: every character as its own key press
                for (const QChar ch : m.value("text").toString()) {
                    QKeyEvent tev(QEvent::KeyPress, ch.toUpper().unicode(), Qt::NoModifier, QString(ch));
                    QApplication::sendEvent(pane, &tev);
                }
            } else {
            const auto k = keys.value(m.value("key").toString().toLower(), {0, {}});
            if (!k.first) { sendError("bad_request", "unknown key", m); return; }
            QKeyEvent ev(QEvent::KeyPress, k.first, k.second);
            QApplication::sendEvent(pane, &ev);
            }
        }
        if (action == "debug_selection" || action == "debug_select" || action == "debug_select_rect" || action == "debug_pane_key") {
            QJsonArray ids;
            for (const QString& k : pane->selection()) if (const SceneItem* i = od->scene()->find(k)) ids.append(i->id);
            send({{"event", "debug_selection"}, {"selected", ids}});
        }
    } else if (action == "debug_open") {
        cx.handled = true;
        od->openItem(keyOf(m.value("item_id").toString()));
    } else if (action == "debug_request_delete") {
        cx.handled = true;
        od->requestDelete(keyOf(m.value("item_id").toString()));
    } else if (action == "debug_request_create") {
        cx.handled = true;
        od->sendCreateRequest(tc, m.value("parent_id").toString(), m.value("type").toString(), m.value("name").toString(),
                              QPoint(m.value("x").toInt(), m.value("y").toInt()));
    }
}
