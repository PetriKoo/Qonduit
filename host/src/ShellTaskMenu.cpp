// The taskbar's window menu (protocol 14): a right click on a window button. The host does not decide the menu's contents: the module that has subscribed to
// task_menu_request events defines it (popup_menu) and commands the window (task_command). Without a subscriber a minimal menu is shown.
#include "ShellInternal.h"

namespace {
bool isMinimizedTask(FrameWindow* sub) { return sub->isHidden() || sub->isMinimized(); }
}  // namespace

FrameWindow* Shell::taskById(int id) const {
    for (FrameWindow* sub : frames_->frames()) if (sub->property("pk_seq").toInt() == id) return sub;
    return nullptr;
}

void Shell::subscribeTaskMenu(ClientConnection* client, bool on) {
    taskMenuSubs_.removeAll(QPointer<QObject>(client));
    taskMenuSubs_.removeAll(QPointer<QObject>());
    if (on) taskMenuSubs_.append(client);
}

void Shell::onTaskMenuRequested(FrameWindow* sub, const QPoint& globalPos) {
    lastTaskMenuPos_ = globalPos;
    for (int i = int(taskMenuSubs_.size()) - 1; i >= 0; --i) {
        auto* client = qobject_cast<ClientConnection*>(taskMenuSubs_[i].data());
        if (!client) continue;
        QJsonObject ev{{"event", "task_menu_request"}, {"task_id", sub->property("pk_seq").toInt()}, {"title", sub->windowTitle()},
                       {"minimized", isMinimizedTask(sub)}, {"maximized", isZoomed(sub)},
                       {"active", sub == frames_->active() && sub->isVisible()}, {"above", sub->property("pk_above").toBool()},
                       {"owner", sub->property("pk_foreign").toBool() ? "x11" : "module"}, {"x", globalPos.x()}, {"y", globalPos.y()}};
        if (wm_) {
            if (const quint32 xid = wm_->xidOf(sub)) {
                ev.insert("xid", qint64(xid));
                ev.insert("workspace", wm_->workspaceOf(xid));
                ev.insert("sticky", wm_->workspaceOf(xid) == -1);
            }
        }
        client->send(ev);
        return;
    }
    showDefaultTaskMenu(sub, globalPos);
}

// The minimal menu without a module: restore/minimize, maximize, close (the texts from the string pack)
void Shell::showDefaultTaskMenu(FrameWindow* sub, const QPoint& globalPos) {
    auto item = [](const char* id, const QString& label) { MenuEntry e; e.id = id; e.label = label; return e; };
    QList<MenuEntry> entries;
    const bool min = isMinimizedTask(sub);
    entries << (min || isZoomed(sub) ? item("restore", uiText("window.restore")) : item("minimize", uiText("window.minimize")));
    if (!isZoomed(sub)) entries << item("maximize", uiText("window.maximize"));
    MenuEntry above = item("above", uiText("window.above"));
    above.check = "check";
    above.checked = sub->property("pk_above").toBool();
    entries << above;
    MenuEntry sep;
    sep.kind = MenuEntry::Kind::Separator;
    entries << sep << item("close", uiText("window.close"));
    const int id = sub->property("pk_seq").toInt();
    objects_->popupMenu(globalPos, entries, [this, id](int, const MenuEntry& e) {
        QString code, err;
        runTaskCommand(id, e.id, {}, &code, &err);
    });
}

bool Shell::popupTaskMenu(ClientConnection* client, int taskId, const QList<MenuEntry>& items, const QPoint* pos, QString* code, QString* error) {
    if (!taskById(taskId)) {
        *code = "not_found";
        *error = "window not found";
        return false;
    }
    const QPoint at = pos ? *pos : lastTaskMenuPos_;
    QPointer<QObject> owner(client);
    objects_->popupMenu(at, items, [owner, taskId](int, const MenuEntry& e) {
        if (e.id.isEmpty()) return;
        if (auto* c = qobject_cast<ClientConnection*>(owner.data()))
            c->send({{"event", "menu_action"}, {"menu", "task"}, {"ref", taskId}, {"id", e.id}});
    });
    return true;
}

void Shell::setWindowAbove(FrameWindow* sub, bool on) {
    if (!sub || sub->property("pk_above").toBool() == on) return;
    sub->setProperty("pk_above", on);
    if (on) frames_->raiseAbove(sub);
    if (wm_) wm_->noteAbove(sub, on);
    taskBar_->scheduleRebuild();
}

bool Shell::runTaskCommand(int taskId, const QString& cmd, const QJsonObject& args, QString* code, QString* error) {
    FrameWindow* sub = taskById(taskId);
    if (!sub) {
        *code = "not_found";
        *error = "window not found";
        return false;
    }
    auto bring = [&] {   // a minimized one is restored and the window activated
        if (isMinimizedTask(sub)) { sub->showNormal(); sub->show(); }
        frames_->activate(sub);
    };
    if (cmd == "close") {
        sub->close();
    } else if (cmd == "minimize") {
        sub->showMinimized();
    } else if (cmd == "restore") {   // minimizing or maximizing undone
        if (isMinimizedTask(sub)) bring();
        else if (isZoomed(sub)) { zoomSub(sub, false, desktop_); frames_->activate(sub); }
        else frames_->activate(sub);
    } else if (cmd == "activate") {
        bring();
    } else if (cmd == "maximize") {
        zoomSub(sub, true, desktop_);
        frames_->activate(sub);
    } else if (cmd == "snap_left" || cmd == "snap_right") {
        snapSub(sub, cmd == "snap_left", desktop_);
        frames_->activate(sub);
    } else if (cmd == "to_workspace" || cmd == "sticky" || cmd == "kill") {   // only for other programs' (X11) windows
        const quint32 xid = wm_ ? wm_->xidOf(sub) : 0;
        if (!xid) {
            *code = "bad_command";
            *error = cmd + ": only for other programs' windows";
            return false;
        }
        QString e;
        bool ok = true;
        if (cmd == "kill") {
            ok = wm_->killWindow(xid, &e);
        } else if (cmd == "sticky") {   // on all workspaces (-1) or only the current one
            const bool on = args.contains("on") ? args.value("on").toBool() : wm_->workspaceOf(xid) != -1;
            ok = wm_->moveToWorkspace(xid, on ? -1 : wm_->currentWorkspace(), &e);
        } else {
            ok = wm_->moveToWorkspace(xid, args.value("workspace").toInt(), &e);
        }
        if (!ok) {
            *code = e == "window not found" ? "not_found" : "bad_command";
            *error = e;
            return false;
        }
    } else if (cmd == "above") {   // always on top: without `on` toggles the state
        setWindowAbove(sub, args.contains("on") ? args.value("on").toBool() : !sub->property("pk_above").toBool());
    } else if (cmd == "move_by" || cmd == "resize_by") {
        if (isZoomed(sub) || isMinimizedTask(sub)) {
            *code = "bad_command";
            *error = cmd + ": a maximized or minimized window cannot be moved or resized";
            return false;
        }
        if (cmd == "move_by") {
            QWidget* vp = frames_->viewport();
            QPoint p = sub->pos() + QPoint(args.value("dx").toInt(), args.value("dy").toInt());
            if (vp) {   // the title bar always stays reachable: the window cannot be moved completely off the desktop
                p.setX(qBound(-(sub->width() - 60), p.x(), vp->width() - 60));
                p.setY(qBound(0, p.y(), vp->height() - 30));
            }
            sub->move(p);
        } else if (auto* f = qobject_cast<WindowFrame*>(sub->widget())) {
            f->resizeBy(args.value("dw").toInt(), args.value("dh").toInt());
        } else {
            sub->resize(qMax(140, sub->width() + args.value("dw").toInt()), qMax(80, sub->height() + args.value("dh").toInt()));
        }
    } else {
        *code = "bad_command";
        *error = "unknown command: " + cmd;
        return false;
    }
    taskBar_->scheduleRebuild();
    return true;
}
