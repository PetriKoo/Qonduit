#include "WindowManagerInternal.h"

// --- työtilat (protokolla 12.7) -----------------------------------------------------------------

QJsonObject WindowManager::workspaceEvent() const {
    QJsonArray names;
    for (int i = 0; i < wsCount_; ++i) names.append(i < wsNames_.size() && !wsNames_[i].isEmpty() ? wsNames_[i] : QString::number(i + 1));
    return QJsonObject{{"event", "wm_workspace"}, {"index", wsCurrent_}, {"count", wsCount_}, {"names", names}};
}

void WindowManager::publishWorkspaces() {
    const uint32_t count = uint32_t(wsCount_), cur = uint32_t(wsCurrent_);
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, root_, a_.numberOfDesktops, kAtomCardinal, 32, 1, &count);
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, root_, a_.currentDesktop, kAtomCardinal, 32, 1, &cur);
    for (const Managed& m : std::as_const(managed_)) {
        const uint32_t d = m.workspace < 0 ? 0xFFFFFFFFu : uint32_t(m.workspace);
        xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, m.win, a_.netWmDesktop, kAtomCardinal, 32, 1, &d);
    }
    QStringList names = wsNames_;
    shell_->setWorkspaces(wsCount_, wsCurrent_, names);
    xcb_flush(conn_);
}

// Näyttää ikkunan vain, jos se kuuluu nykyiseen työtilaan (tai kaikkiin); pienennetty ikkuna pysyy pienennettynä
void WindowManager::applyWorkspace(Managed& m) {
    if (!m.sub) return;
    const bool shouldShow = m.workspace < 0 || m.workspace == wsCurrent_;
    if (shouldShow == !m.wsHidden) return;
    if (!shouldShow) {
        m.hiddenState = stateOf(m);
        m.wsHidden = true;
        m.sub->setProperty("pk_ws_hidden", true);
        if (m.sub->isVisible()) m.sub->hide();
    } else {
        m.wsHidden = false;
        m.sub->setProperty("pk_ws_hidden", false);
        if (m.hiddenState != "minimized") m.sub->show();
    }
    shell_->refreshTaskbar();
}

bool WindowManager::setWorkspaces(int count, const QStringList& names, QString* error) {
    if (count < 1 || count > 16) {
        if (error) *error = "count: 1–16";
        return false;
    }
    for (const QString& n : names) {
        if (n.size() > 32) {
            if (error) *error = "nimi liian pitkä (enintään 32 merkkiä)";
            return false;
        }
    }
    wsCount_ = count;
    wsNames_ = names;
    if (wsCurrent_ >= count) wsCurrent_ = count - 1;
    for (Managed& m : managed_) {
        if (m.workspace >= count) m.workspace = count - 1;
        applyWorkspace(m);
    }
    publishWorkspaces();
    emit wmEvent(workspaceEvent());
    return true;
}

bool WindowManager::switchWorkspace(int index) {
    if (index < 0 || index >= wsCount_) return false;
    if (index == wsCurrent_) return true;
    if (lastActive_ && find(lastActive_)) wsLastActive_[wsCurrent_] = lastActive_;
    wsCurrent_ = index;
    for (Managed& m : managed_) applyWorkspace(m);
    publishWorkspaces();
    emit wmEvent(workspaceEvent());
    // Aktivoi työtilan edellinen aktiivinen ikkuna, muuten päällimmäinen
    xcb_window_t target = 0;
    auto usable = [&](xcb_window_t w) {
        const Managed* m = find(w);
        return m && !m->wsHidden && m->sub && m->sub->isVisible() && (m->workspace < 0 || m->workspace == index);
    };
    if (wsLastActive_.contains(index) && usable(wsLastActive_[index])) target = wsLastActive_[index];
    for (int i = order_.size() - 1; i >= 0 && !target; --i) if (usable(order_[i])) target = order_[i];
    if (target) {
        activate(target);
    } else if (QWindow* w = shell_->windowHandle()) {
        w->requestActivate();
    }
    return true;
}

quint32 WindowManager::xidOf(FrameWindow* sub) const {
    if (!sub) return 0;
    for (auto it = managed_.constBegin(); it != managed_.constEnd(); ++it) if (it->sub == sub) return it->win;
    return 0;
}

int WindowManager::workspaceOf(quint32 xid) const {
    auto it = managed_.constFind(xid);
    return it == managed_.constEnd() ? -2 : it->workspace;
}

bool WindowManager::moveToWorkspace(quint32 xid, int workspace, QString* error) {
    Managed* m = find(xid);
    if (!m) {
        if (error) *error = "ikkunaa ei löydy";
        return false;
    }
    if (workspace < -1 || workspace >= wsCount_) {
        if (error) *error = QString("workspace: -1 (kaikki) tai 0–%1").arg(wsCount_ - 1);
        return false;
    }
    m->workspace = workspace;
    applyWorkspace(*m);
    const uint32_t d = workspace < 0 ? 0xFFFFFFFFu : uint32_t(workspace);
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, xid, a_.netWmDesktop, kAtomCardinal, 32, 1, &d);
    xcb_flush(conn_);
    emit wmEvent(QJsonObject{{"event", "wm_window_workspace"}, {"xid", qint64(xid)}, {"workspace", workspace}});
    return true;
}
