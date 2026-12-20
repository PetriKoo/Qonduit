#include "ServerInternal.h"

QString DebugCtx::keyOf(const QString& id) const { return id == Scene::rootKey() ? id : Scene::makeKey(tc, id); }

// QML target: a component of the module's window, or the host's own (window_id "@taskbar", "@startmenu", "@frame", "@statusbar:<id>", "@iconpane:<id>" etc.)
QmlView* DebugCtx::qmlTarget(const QJsonObject& msg) const {
    Shell* shell = self->server_->shell();
    const QString wid = msg.value("window_id").toString();
    if (wid.startsWith("@statusbar:")) return od->statusView(keyOf(wid.mid(11)));   // a container window's status bar
    if (wid.startsWith("@iconpane:")) {   // a given container's pane (the container's id)
        ItemPane* pane = od->paneFor(keyOf(wid.mid(10)));
        return pane ? pane->paneView() : nullptr;
    }
    if (wid.startsWith('@')) return shell->debugQml(wid.mid(1));
    ManagedWindow* mw = tc->windows_.value(wid);
    return mw ? qobject_cast<QmlView*>(mw->widgets.value(msg.value("target_id").toString())) : nullptr;
}

QWidget* DebugCtx::targetWidget() const {
    ManagedWindow* w = tc->windows_.value(m.value("window_id").toString());
    return w ? w->widgets.value(m.value("target_id").toString()) : nullptr;
}

// Test commands (only --allow-debug). An optional client_id aims the command at another module's window/object.
void ClientConnection::debugAction(const QString& action, const QJsonObject& m) {
    ClientConnection* tc = this;
    if (m.contains("client_id")) {
        tc = server_->clientById(m.value("client_id").toInt());
        if (!tc) { sendError("not_found", "module not found", m); return; }
    }
    DebugCtx cx{this, tc, action, m, server_->shell()->objects()};
    debugGeneral(cx);
    if (!cx.handled) debugQml(cx);
    if (!cx.handled) debugPane(cx);
    if (!cx.handled) sendError("unknown_action", "unknown debug action", m);
}


void ClientConnection::debugGeneral(DebugCtx& cx) {
    ClientConnection* tc = cx.tc;
    ObjectDesktop* od = cx.od;
    const QString& action = cx.action;
    const QJsonObject& m = cx.m;
    auto keyOf = [&](const QString& id) { return cx.keyOf(id); };
    auto qmlTarget = [&](const QJsonObject& msg) { return cx.qmlTarget(msg); };
    auto targetWidget = [&]() { return cx.targetWidget(); };
    (void)tc; (void)od; (void)keyOf; (void)qmlTarget; (void)targetWidget;

    if (action == "debug_screenshot") {
        cx.handled = true;
        server_->shell()->grab().save(m.value("path").toString());
    } else if (action == "debug_state") {
        cx.handled = true;
        QJsonArray list, prompts, boxes;
        for (ClientConnection* c : server_->clients()) {
            for (auto it = c->windows_.begin(); it != c->windows_.end(); ++it) {
                list.append(QJsonObject{{"client_id", c->id_}, {"app", c->app_}, {"window_id", it.key()},
                                        {"title", it.value()->sub ? it.value()->sub->windowTitle() : QString()},
                                        {"x", it.value()->sub ? it.value()->sub->x() : 0}, {"y", it.value()->sub ? it.value()->sub->y() : 0},
                                        {"width", it.value()->sub ? it.value()->sub->width() : 0}, {"height", it.value()->sub ? it.value()->sub->height() : 0},
                                        {"screen", !it.value()->screen.isNull()}});
            }
            for (const QPointer<QInputDialog>& p : c->prompts_) {
                if (p && p->isVisible()) prompts.append(QJsonObject{{"client_id", c->id_}, {"text", p->labelText()}, {"value", p->textValue()}});
            }
            for (const QPointer<QMessageBox>& b : c->boxes_) {
                if (b && b->isVisible()) boxes.append(QJsonObject{{"client_id", c->id_}, {"text", b->text()}});
            }
        }
        send({{"event", "debug_state"}, {"windows", list}, {"prompts", prompts}, {"boxes", boxes}});
    } else if (action == "debug_start_menu") {
        cx.handled = true;
        send({{"event", "debug_menu"}, {"menu", "start"}, {"items", server_->shell()->debugStartMenu()}});
    } else if (action == "debug_start_click") {
        cx.handled = true;
        if (!server_->shell()->debugTriggerStart(m.value("id").toString())) sendError("not_found", "menu entry not found", m);
    } else if (action == "debug_item_menu" || action == "debug_item_menu_click") {
        cx.handled = true;
        const QString key = keyOf(m.value("item_id").toString());
        const QList<MenuEntry> entries = od->itemMenu(key);
        if (!od->scene()->find(key)) { sendError("not_found", "object not found", m); return; }
        if (action == "debug_item_menu") {
            send({{"event", "debug_menu"}, {"menu", "item"}, {"items", Menus::toJson(entries)}});
        } else if (const MenuEntry* e = Menus::find(entries, m.value("id").toString())) {
            od->triggerItemMenu(key, *e);
        } else {
            sendError("not_found", "menu entry not found", m);
        }
    } else if (action == "debug_background_menu" || action == "debug_background_menu_click") {
        cx.handled = true;
        const QString key = keyOf(m.value("container_id").toString());
        const QList<BackgroundItem> items = od->backgroundItems(key);
        if (action == "debug_background_menu") {
            QJsonArray arr;
            for (const BackgroundItem& b : items) {
                arr.append(b.entry.kind == MenuEntry::Kind::Separator ? QJsonObject{{"type", "separator"}}
                           : QJsonObject{{"type", "item"}, {"id", b.entry.id}, {"label", b.entry.label}, {"create", b.create}});
            }
            send({{"event", "debug_menu"}, {"menu", "background"}, {"items", arr}});
        } else {
            bool found = false;
            for (const BackgroundItem& b : items) {
                if (b.entry.kind == MenuEntry::Kind::Item && b.entry.id == m.value("id").toString()) {
                    const QPoint pos(m.value("x").toInt(), m.value("y").toInt());
                    if (m.value("dialog").toBool()) {   // the name question opens from the event loop: the modal fallback window does not block the next test commands
                        QTimer::singleShot(0, od, [od, key, b, pos] { od->triggerBackground(key, b, pos, nullptr, true); });
                    } else {
                        od->triggerBackground(key, b, pos, nullptr, false);
                    }
                    found = true;
                    break;
                }
            }
            if (!found) sendError("not_found", "menu entry not found", m);
        }
    } else if (action == "debug_theme") {
        cx.handled = true;
        send({{"event", "debug_theme"}, {"theme", Theme::instance().dump()}, {"strings", Strings::instance().dump()}});
    } else if (action == "debug_modal") {
        cx.handled = true;
        // An open modal dialog (the host's fallbacks: QInputDialog, QMessageBox): state and control.
        // do = accept | reject (QInputDialog: text sets the text first) or click (QMessageBox: button = the button's text)
        QWidget* w = QApplication::activeModalWidget();
        QJsonObject out{{"event", "debug_modal"}, {"open", w != nullptr}};
        if (auto* in = qobject_cast<QInputDialog*>(w)) {
            out.insert("kind", "input");
            out.insert("title", in->windowTitle());
            out.insert("label", in->labelText());
            out.insert("text", in->textValue());
            if (m.contains("text")) in->setTextValue(m.value("text").toString());
            const QString act = m.value("do").toString();
            if (act == "accept") QTimer::singleShot(0, in, &QDialog::accept);
            else if (act == "reject") QTimer::singleShot(0, in, &QDialog::reject);
        } else if (auto* box = qobject_cast<QMessageBox*>(w)) {
            out.insert("kind", "message");
            out.insert("title", box->windowTitle());
            out.insert("text", box->text());
            QJsonArray buttons;
            for (QAbstractButton* b : box->buttons()) buttons.append(b->text());
            out.insert("buttons", buttons);
            if (m.value("do").toString() == "click") {
                for (QAbstractButton* b : box->buttons()) if (b->text() == m.value("button").toString()) QTimer::singleShot(0, b, &QAbstractButton::click);
            }
        }
        send(out);
    } else if (action == "debug_tray_click") {
        cx.handled = true;
        server_->shell()->debugTrayClick(m.value("id").toInt(), m.value("button").toString("left"), m.value("delta").toInt());
    } else if (action == "debug_task_menu") {
        cx.handled = true;   // a right click on a taskbar row (row, from 0)
        if (!server_->shell()->debugTaskMenu(m.value("row").toInt(0))) sendError("not_found", "the taskbar has no such row", m);
    } else if (action == "debug_tray") {
        cx.handled = true;
        send(server_->shell()->debugTray());
    } else if (action == "debug_ui") {
        cx.handled = true;
        send(server_->shell()->debugUi());
    } else if (action == "debug_screen_dismiss") {
        cx.handled = true;
        // Simulates a click (kind = click) or a key (key) for a full-screen view
        ManagedWindow* w = tc->windows_.value(m.value("window_id").toString());
        auto* screen = w ? qobject_cast<ScreenWidget*>(w->screen.data()) : nullptr;
        if (!screen) { sendError("not_found", "view not found", m); return; }
        send({{"event", "debug_dismiss"}, {"closed", screen->debugDismiss(m.value("kind").toString("click"))}});
    } else if (action == "debug_wm" || action == "debug_wm_close" || action == "debug_wm_activate") {
        cx.handled = true;
        // The state of window management and the managed windows (other programs' windows)
        WindowManager* wm = server_->shell()->windowManager();
        if (action == "debug_wm") {
            const QMargins st = wm ? wm->struts() : QMargins();
            send({{"event", "debug_wm"}, {"enabled", wm != nullptr}, {"windows", wm ? wm->debugWindows() : QJsonArray()},
                  {"struts", QJsonObject{{"left", st.left()}, {"top", st.top()}, {"right", st.right()}, {"bottom", st.bottom()}}}});
        } else if (!wm) {
            sendError("not_found", "window management is not in use", m);
        } else {
            const quint32 xid = quint32(m.value("xid").toDouble());
            if (!(action == "debug_wm_close" ? wm->debugClose(xid) : wm->debugActivate(xid))) sendError("not_found", "window not found", m);
        }
    } else if (action == "debug_scene") {
        cx.handled = true;
        send(od->debugScene());
    } else if (action == "debug_shutdown_dialog") {
        cx.handled = true;
        // The shutdown confirmation (QML): state and control; answer = yes | no | escape | enter (the answer describes the state before the action)
        send(server_->shell()->debugShutdown(m.value("answer").toString()));
    } else if (action == "debug_answer_prompt") {
        cx.handled = true;
        // Answers the latest open question; value null = cancel
        for (int i = tc->qmlDialogs_.size() - 1; i >= 0; --i) {   // the module's QML window
            QmlDialog* d = tc->qmlDialogs_[i];
            if (!d || d->answeredAlready() || !d->isVisible()) continue;
            if (m.value("value").isNull()) d->answer(d->cancelId(), QString());
            else d->answer("ok", m.value("value").toString());
            return;
        }
        for (int i = tc->prompts_.size() - 1; i >= 0; --i) {
            QInputDialog* p = tc->prompts_[i];
            if (!p || !p->isVisible()) continue;
            if (m.value("value").isNull()) {
                p->reject();
            } else {
                p->setTextValue(m.value("value").toString());
                p->accept();
            }
            return;
        }
        sendError("not_found", "no open question", m);
    } else if (action == "debug_answer_box") {
        cx.handled = true;
        for (int i = tc->qmlDialogs_.size() - 1; i >= 0; --i) {   // the module's QML window: button = the button's id
            QmlDialog* d = tc->qmlDialogs_[i];
            if (!d || d->answeredAlready() || !d->isVisible()) continue;
            d->answer(m.value("button").toString(), QString());
            return;
        }
        const QHash<QString, QString> labels{{"ok", uiText("button.ok")}, {"yes", uiText("button.yes")},
                                             {"no", uiText("button.no")}, {"cancel", uiText("button.cancel")}};
        for (int i = tc->boxes_.size() - 1; i >= 0; --i) {
            QMessageBox* b = tc->boxes_[i];
            if (!b || !b->isVisible()) continue;
            for (QAbstractButton* btn : b->buttons()) {
                if (btn->text() == labels.value(m.value("button").toString())) { btn->click(); return; }
            }
        }
        sendError("not_found", "no open message box or button", m);
    } else if (action == "debug_type") {
        cx.handled = true;
        QWidget* t = targetWidget();
        if (auto* e = qobject_cast<QLineEdit*>(t)) e->setText(m.value("text").toString());
        else if (auto* a = qobject_cast<QPlainTextEdit*>(t)) a->setPlainText(m.value("text").toString());
        else sendError("not_found", "text field not found", m);
    } else if (action == "debug_widgets") {
        cx.handled = true;
        // The texts of the window's components (id -> text): tests can check what the user would see
        ManagedWindow* w = tc->windows_.value(m.value("window_id").toString());
        if (!w) { sendError("not_found", "window not found", m); return; }
        QJsonObject texts;
        for (auto it = w->widgets.begin(); it != w->widgets.end(); ++it) {
            QWidget* x = it.value();
            if (!x) continue;
            if (auto* l = qobject_cast<QLabel*>(x)) texts.insert(it.key(), l->text());
            else if (auto* b = qobject_cast<QAbstractButton*>(x)) texts.insert(it.key(), b->text());
            else if (auto* e = qobject_cast<QLineEdit*>(x)) texts.insert(it.key(), e->text());
            else if (auto* a = qobject_cast<QPlainTextEdit*>(x)) texts.insert(it.key(), a->toPlainText());
        }
        send({{"event", "debug_widgets"}, {"window_id", m.value("window_id")}, {"widgets", texts}});
    } else if (action == "debug_close_window") {
        cx.handled = true;
        // As if the user closed the window: the module gets a window_closed event
        ManagedWindow* w = tc->windows_.value(m.value("window_id").toString());
        if (!w || (!w->sub && w->screen.isNull())) { sendError("not_found", "window not found", m); return; }
        if (w->sub) w->sub->close();
        else if (auto* screen = qobject_cast<ScreenWidget*>(w->screen.data())) screen->closeScreen("dismissed", true);
    } else if (action == "debug_click" || action == "debug_activate_row") {
        cx.handled = true;
        QWidget* target = targetWidget();
        if (!target) { sendError("not_found", "component not found", m); return; }
        if (auto* b = qobject_cast<QAbstractButton*>(target)) {
            b->click();
        } else if (auto* t = qobject_cast<QTableView*>(target)) {
            const QModelIndex idx = t->model() ? t->model()->index(m.value("row").toInt(), 0) : QModelIndex();
            if (idx.isValid()) {
                t->setCurrentIndex(idx);
                emit t->activated(idx);
            }
        }
    }
}
