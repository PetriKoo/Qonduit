// Tehtäväpalkin ikkunavalikko (protokolla 14): oikea painike ikkunapainikkeessa. Isäntä ei päätä valikon sisältöä: moduuli, joka on tilannut
// task_menu_request-tapahtumat, määrittelee sen (popup_menu) ja käskee ikkunaa (task_command). Ilman tilaajaa näytetään vähimmäisvalikko.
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

// Vähimmäisvalikko ilman moduulia: palauta/pienennä, suurenna, sulje (tekstit kielipaketista)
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
        *error = "ikkunaa ei löydy";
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
        *error = "ikkunaa ei löydy";
        return false;
    }
    auto bring = [&] {   // pienennetty palautetaan ja ikkuna aktivoidaan
        if (isMinimizedTask(sub)) { sub->showNormal(); sub->show(); }
        frames_->activate(sub);
    };
    if (cmd == "close") {
        sub->close();
    } else if (cmd == "minimize") {
        sub->showMinimized();
    } else if (cmd == "restore") {   // pienennys tai suurennus pois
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
    } else if (cmd == "to_workspace" || cmd == "sticky" || cmd == "kill") {   // vain muiden ohjelmien (X11) ikkunoille
        const quint32 xid = wm_ ? wm_->xidOf(sub) : 0;
        if (!xid) {
            *code = "bad_command";
            *error = cmd + ": vain muiden ohjelmien ikkunoille";
            return false;
        }
        QString e;
        bool ok = true;
        if (cmd == "kill") {
            ok = wm_->killWindow(xid, &e);
        } else if (cmd == "sticky") {   // kaikissa työtiloissa (-1) tai vain nykyisessä
            const bool on = args.contains("on") ? args.value("on").toBool() : wm_->workspaceOf(xid) != -1;
            ok = wm_->moveToWorkspace(xid, on ? -1 : wm_->currentWorkspace(), &e);
        } else {
            ok = wm_->moveToWorkspace(xid, args.value("workspace").toInt(), &e);
        }
        if (!ok) {
            *code = e == "ikkunaa ei löydy" ? "not_found" : "bad_command";
            *error = e;
            return false;
        }
    } else if (cmd == "above") {   // aina päällimmäisenä: `on` puuttuessaan vaihtaa tilaa
        setWindowAbove(sub, args.contains("on") ? args.value("on").toBool() : !sub->property("pk_above").toBool());
    } else if (cmd == "move_by" || cmd == "resize_by") {
        if (isZoomed(sub) || isMinimizedTask(sub)) {
            *code = "bad_command";
            *error = cmd + ": suurennettua tai pienennettyä ikkunaa ei voi siirtää eikä sen kokoa muuttaa";
            return false;
        }
        if (cmd == "move_by") {
            QWidget* vp = frames_->viewport();
            QPoint p = sub->pos() + QPoint(args.value("dx").toInt(), args.value("dy").toInt());
            if (vp) {   // otsikkopalkki jää aina tavoitettavaan paikkaan: ikkunaa ei voi siirtää kokonaan pois työpöydältä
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
        *error = "tuntematon komento: " + cmd;
        return false;
    }
    taskBar_->scheduleRebuild();
    return true;
}
