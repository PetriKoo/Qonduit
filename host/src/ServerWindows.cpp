#include "ServerInternal.h"

void ClientConnection::createWindow(const QJsonObject& m) {
    const QString id = m.value("window_id").toString();
    if (id.isEmpty() || id.size() > 128) { sendError("bad_window", "window_id is missing or too long", m); return; }
    if (windows_.contains(id)) { sendError("duplicate_window", "the window already exists: " + id, m); return; }

    auto* mw = new ManagedWindow(this, id);
    QString code, err;
    QWidget* content = UiBuilder::build(m, mw, server_->cacheDir(), &code, &err);
    if (!content) {
        delete mw;
        sendError(code.isEmpty() ? "bad_window" : code, err, m);
        return;
    }
    const int w = qBound(100, m.value("width").toInt(640), 16384);
    const int h = qBound(100, m.value("height").toInt(480), 16384);
    FrameWindow* sub = server_->shell()->addWindow(content, m.value("title").toString(id), QSize(w, h));
    if (m.value("center").toBool()) {   // centered on the desktop area (e.g. dialogs)
        const QSize area = server_->shell()->desktop()->viewport()->size();
        sub->move(qMax(0, (area.width() - sub->width()) / 2), qMax(0, (area.height() - sub->height()) / 2));
    }
    mw->sub = sub;
    windows_.insert(id, mw);

    connect(sub, &QObject::destroyed, this, [this, id, mw] {
        if (windows_.value(id) == mw) windows_.remove(id);   // does not remove a newer window created with the same id
        if (!mw->closedByModule) send({{"event", "window_closed"}, {"window_id", id}, {"reason", "user"}});
        mw->deleteLater();   // only when the child components (models) have been destroyed
    });
}

// A full-screen view (protocol chapter 8): the same content model as a window, but covers the whole shell
void ClientConnection::createScreen(const QJsonObject& m) {
    const QString id = m.value("screen_id").toString();
    if (id.isEmpty() || id.size() > 128) { sendError("bad_window", "screen_id is missing or too long", m); return; }
    if (windows_.contains(id)) { sendError("duplicate_window", "a view or window already exists: " + id, m); return; }

    ScreenWidget::Options opt;
    auto bad = [&](const QString& msg) { sendError("bad_window", msg, m); };
    auto num = [&](const char* key, int min, int max, int* out) {
        if (!m.contains(key)) return true;
        const QJsonValue v = m.value(key);
        if (!v.isDouble() || v.toDouble() != int(v.toDouble()) || v.toInt() < min || v.toInt() > max) {
            bad(QString("%1: must be an integer %2–%3").arg(key).arg(min).arg(max));
            return false;
        }
        *out = v.toInt();
        return true;
    };
    opt.background = m.value("background").toString("wallpaper");
    if (opt.background != "wallpaper" && !QColor::isValidColorName(opt.background)) { bad("background: wallpaper or a color"); return; }
    if (!num("fade_in", 0, 10000, &opt.fadeIn) || !num("hold", 0, 3600000, &opt.hold) || !num("fade_out", 0, 10000, &opt.fadeOut)
        || !num("spacing", 0, 200, &opt.spacing)) return;
    opt.dismiss = m.value("dismiss").toString("none");
    if (opt.dismiss != "none" && opt.dismiss != "click" && opt.dismiss != "key" && opt.dismiss != "any") { bad("dismiss: none, click, key or any"); return; }
    if (m.contains("margins")) {
        const QJsonArray mg = m.value("margins").toArray();
        if (mg.size() != 4) { bad("margins: a list of four integers [left, top, right, bottom]"); return; }
        opt.margins = QMargins(qBound(0, mg[0].toInt(), 500), qBound(0, mg[1].toInt(), 500), qBound(0, mg[2].toInt(), 500), qBound(0, mg[3].toInt(), 500));
    }

    auto* mw = new ManagedWindow(this, id);
    QString code, err;
    QWidget* content = UiBuilder::build(m, mw, server_->cacheDir(), &code, &err);
    if (!content) {
        delete mw;
        sendError(code.isEmpty() ? "bad_window" : code, err, m);
        return;
    }
    auto* screen = new ScreenWidget(content, opt, nullptr);
    mw->screen = screen;
    windows_.insert(id, mw);
    connect(screen, &ScreenWidget::closed, this, [this, id, mw](const QString& reason) {
        if (!mw->closedByModule) send({{"event", "window_closed"}, {"window_id", id}, {"reason", reason}});
    });
    connect(screen, &QObject::destroyed, this, [this, id, mw] {
        if (windows_.value(id) == mw) windows_.remove(id);
        mw->deleteLater();
    });
    server_->shell()->addScreen(screen);
    if (!mw->autofocus.isEmpty()) {
        if (QWidget* f = mw->widgets.value(mw->autofocus)) f->setFocus();
    }
}

// Window management commands and subscription (protocol chapter 12)
void ClientConnection::wmAction(const QString& action, const QJsonObject& m) {
    WindowManager* wm = server_->shell()->windowManager();
    if (!wm) { sendError("no_wm", "window management is not in use (not X11 or another window manager is running)", m); return; }
    if (action == "wm_subscribe") {
        if (!wmConn_) wmConn_ = connect(wm, &WindowManager::wmEvent, this, [this](const QJsonObject& e) { send(e); });
        send(wm->area());
        send(wm->workspaceEvent());
        const QJsonArray list = wm->windows();
        for (const QJsonValue& w : list) send({{"event", "wm_window_added"}, {"window", w}});
    } else if (action == "wm_unsubscribe") {
        if (wmConn_) QObject::disconnect(wmConn_);
        wmConn_ = QMetaObject::Connection();
    } else if (action == "wm_list") {
        send({{"event", "wm_windows"}, {"windows", wm->windows()}, {"area", wm->area()}});
    } else if (action == "wm_set_keys") {
        if (!m.value("keys").isArray()) { sendError("bad_keys", "keys: must be a list", m); return; }
        QString err;
        QStringList failed;
        if (!wm->setKeys(this, m.value("keys").toArray(), &err, &failed)) { sendError("bad_keys", err, m); return; }
        if (!wmKeyConn_) {
            wmKeyConn_ = connect(wm, &WindowManager::keyPressed, this, [this](QObject* owner, const QString& id) {
                if (owner == this) send({{"event", "wm_key"}, {"id", id}});
            });
        }
        if (!failed.isEmpty()) send({{"event", "wm_key_failed"}, {"ids", QJsonArray::fromStringList(failed)}});
    } else if (action == "wm_set_workspaces") {
        const QJsonValue c = m.value("count");
        QStringList names;
        if (m.contains("names")) {
            if (!m.value("names").isArray()) { sendError("bad_wm_command", "names: must be a list", m); return; }
            for (const QJsonValue& n : m.value("names").toArray()) names << n.toString();
        }
        QString err;
        if (!c.isDouble() || c.toDouble() != int(c.toDouble())) { sendError("bad_wm_command", "count: an integer 1–16", m); return; }
        if (!wm->setWorkspaces(c.toInt(), names, &err)) sendError("bad_wm_command", err, m);
    } else if (action == "wm_workspace") {
        const QJsonValue i = m.value("index");
        if (!i.isDouble() || !wm->switchWorkspace(i.toInt(-1))) sendError("bad_wm_command", "index: the workspace's number (from 0)", m);
    } else if (action == "wm_move_to_workspace") {
        const QJsonValue x = m.value("xid"), w = m.value("workspace");
        if (!x.isDouble() || x.toDouble() < 1 || !w.isDouble()) { sendError("bad_wm_command", "xid and workspace are required", m); return; }
        QString err;
        if (!wm->moveToWorkspace(quint32(x.toDouble()), w.toInt(), &err)) sendError(err == "window not found" ? "not_found" : "bad_wm_command", err, m);
    } else if (action == "wm_set_rules") {
        if (!m.value("rules").isArray()) { sendError("bad_rules", "rules: must be a list", m); return; }
        QString err;
        if (!wm->setRules(this, m.value("rules").toArray(), &err)) sendError("bad_rules", err, m);
    } else {
        const QJsonValue x = m.value("xid");
        if (!x.isDouble() || x.toDouble() < 1) { sendError("bad_wm_command", "xid is missing", m); return; }
        const quint32 xid = quint32(x.toDouble());
        QString err;
        bool ok = false;
        if (action == "wm_move_resize") ok = wm->moveResize(xid, m, &err);
        else if (action == "wm_state") ok = wm->setState(xid, m.value("state").toString(), &err);
        else if (action == "wm_activate") ok = wm->activateWindow(xid);
        else ok = wm->closeWindow(xid);
        if (!ok) sendError(err.isEmpty() || err == "window not found" ? "not_found" : "bad_wm_command", err.isEmpty() ? "window not found" : err, m);
    }
}

void ClientConnection::closeWindow(const QJsonObject& m) {
    if (ManagedWindow* w = windowFor(m)) {
        w->closedByModule = true;
        windows_.remove(w->windowId());   // out of the list at once; Qt destroys the window a little later
        if (w->sub) w->sub->close();
        else if (auto* screen = qobject_cast<ScreenWidget*>(w->screen.data())) screen->closeScreen("module", false);
    }
}

// A message and question window as the module's QML (target dialog); returns false if there is no QML (then Qt's own windows)
bool ClientConnection::showQmlDialog(const QString& title, const QString& text, const QString& kind, const QStringList& buttons, bool input, const QString& initial,
                                     std::function<void(const QString&, const QString&)> done) {
    if (!ShellQml::instance().has("dialog")) return false;
    const QHash<QString, QString> labels{{"ok", uiText("button.ok")}, {"yes", uiText("button.yes")}, {"no", uiText("button.no")}, {"cancel", uiText("button.cancel")}};
    QStringList ids;
    for (const QString& b : buttons) if (labels.contains(b) && !ids.contains(b)) ids << b;
    if (ids.isEmpty()) ids << "ok";
    QVariantList buttonData;
    for (const QString& id : std::as_const(ids)) buttonData.append(QVariantMap{{"id", id}, {"label", labels.value(id)}});
    const QString cancelId = ids.contains("cancel") ? "cancel" : ids.contains("no") ? "no" : ids.first();
    QVariantMap colors;
    for (const char* k : {"panel_bg", "panel_text", "accent", "accent_hover"}) colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
    QVariantMap data{{"colors", colors}, {"kind", kind}, {"text", text}, {"title", title}, {"input", input}, {"initial", initial}, {"buttons", buttonData},
                     {"defaultId", ids.first()}, {"cancelId", cancelId}};
    int longest = 0, lines = 0;
    for (const QString& line : text.split('\n')) {
        longest = qMax(longest, int(line.size()));
        lines += 1 + int(line.size()) / 56;
    }
    const int width = longest > 56 ? 560 : 440;
    const int height = qBound(210, 160 + lines * 21 + (input ? 46 : 0), 540);
    QmlDialog* dlg = QmlDialog::create("dialog", data, QSize(width, height), server_->shell());
    if (!dlg) return false;
    qmlDialogs_ << dlg;
    connect(dlg, &QmlDialog::answered, this, [done](const QString& button, const QString& value) { done(button, value); });
    connect(dlg, &QDialog::finished, this, [dlg, cancelId, done] { if (!dlg->answeredAlready()) done(cancelId, QString()); });   // closed without answering = cancel
    dlg->open();
    return true;
}

void ClientConnection::showMessageBox(const QJsonObject& m) {
    {   // the module's QML
        QStringList names;
        for (const QJsonValue& v : m.value("buttons").toArray()) names << v.toString();
        const QString messageId = m.value("message_id").toString();
        if (showQmlDialog(m.value("title").toString(app_), m.value("text").toString(), m.value("kind").toString("info"), names, false, QString(),
                          [this, messageId](const QString& button, const QString&) { send({{"event", "message_box_result"}, {"message_id", messageId}, {"button", button}}); }))
            return;
    }
    const QString messageId = m.value("message_id").toString();
    const QString kind = m.value("kind").toString("info");
    QMessageBox::Icon icon = QMessageBox::Information;
    if (kind == "question") icon = QMessageBox::Question;
    else if (kind == "warning") icon = QMessageBox::Warning;
    else if (kind == "error") icon = QMessageBox::Critical;

    auto* box = new QMessageBox(icon, m.value("title").toString(app_), m.value("text").toString(), QMessageBox::NoButton, server_->shell());
    box->setAttribute(Qt::WA_DeleteOnClose);

    const QHash<QString, QPair<QString, QMessageBox::ButtonRole>> known{
        {"ok", {uiText("button.ok"), QMessageBox::AcceptRole}}, {"yes", {uiText("button.yes"), QMessageBox::YesRole}},
        {"no", {uiText("button.no"), QMessageBox::NoRole}}, {"cancel", {uiText("button.cancel"), QMessageBox::RejectRole}}};
    QJsonArray names = m.value("buttons").toArray();
    if (names.isEmpty()) names.append("ok");
    QHash<QAbstractButton*, QString> byButton;
    for (const QJsonValue& n : std::as_const(names)) {
        if (!known.contains(n.toString())) continue;
        const auto& def = known.value(n.toString());
        byButton.insert(box->addButton(def.first, def.second), n.toString());
    }
    // Closing without a choice: cancel, no or ok depending on what is offered
    QString fallback = "ok";
    for (const char* name : {"no", "cancel"}) {
        for (const QString& v : std::as_const(byButton)) if (v == name) fallback = name;
    }
    connect(box, &QDialog::finished, this, [this, box, messageId, byButton, fallback] {
        const QString chosen = byButton.value(box->clickedButton(), fallback);
        send({{"event", "message_box_result"}, {"message_id", messageId}, {"button", chosen}});
    });
    boxes_ << box;
    box->open();
}

// Object desktop commands (protocol chapter 7)
void ClientConnection::objectAction(const QString& action, const QJsonObject& m) {
    ObjectDesktop* od = server_->shell()->objects();
    QString code, err;
    bool ok = true;
    if (action == "define_type") ok = od->defineType(this, m, &code, &err);
    else if (action == "define_icon") ok = od->defineIcon(this, m, &code, &err);
    else if (action == "item_add") ok = od->addItem(this, m, &code, &err);
    else if (action == "item_remove") ok = od->removeItem(this, m, &code, &err);
    else if (action == "item_move") ok = od->moveItem(this, m, &code, &err);
    else if (action == "item_arrange") ok = od->arrangeItems(this, m, &code, &err);
    else if (action == "item_update") ok = od->updateItem(this, m, &code, &err);
    else od->dropResult(this, m);
    if (!ok) sendError(code, err, m);
}

void ClientConnection::showPrompt(const QJsonObject& m) {
    const QString promptId = m.value("prompt_id").toString();
    if (showQmlDialog(m.value("title").toString(app_), m.value("text").toString(), "question", {"ok", "cancel"}, true, m.value("default").toString(),
                      [this, promptId](const QString& button, const QString& value) {
                          send({{"event", "prompt_result"}, {"prompt_id", promptId}, {"value", button == "ok" ? QJsonValue(value) : QJsonValue(QJsonValue::Null)}});
                      }))
        return;
    auto* dlg = new QInputDialog(server_->shell());
    dlg->setAttribute(Qt::WA_DeleteOnClose);
    dlg->setWindowTitle(m.value("title").toString(app_));
    dlg->setLabelText(m.value("text").toString());
    dlg->setTextValue(m.value("default").toString());
    dlg->setOkButtonText(uiText("button.ok"));
    dlg->setCancelButtonText(uiText("button.cancel"));
    connect(dlg, &QDialog::finished, this, [this, dlg, promptId](int result) {
        send({{"event", "prompt_result"}, {"prompt_id", promptId},
              {"value", result == QDialog::Accepted ? QJsonValue(dlg->textValue()) : QJsonValue(QJsonValue::Null)}});
    });
    prompts_ << dlg;
    dlg->open();
}

// Test commands (only --allow-debug). An optional client_id aims the command at another module's window/object.
