#include "WindowManagerInternal.h"

// WM_NORMAL_HINTS: the minimum and maximum client area size (PMinSize 16, PMaxSize 32); increments and aspect ratio are not followed
QSize SizeHints::constrain(QSize s) const {
    if (maxAspectDen > 0 && s.height() > 0 && s.width() * maxAspectDen > s.height() * maxAspectNum) s.setWidth(s.height() * maxAspectNum / maxAspectDen);   // too wide
    if (minAspectDen > 0 && s.width() > 0 && s.width() * minAspectDen < s.height() * minAspectNum) s.setHeight(s.width() * minAspectDen / minAspectNum);   // too tall
    if (inc.isValid() && inc.width() > 0 && inc.height() > 0) {
        const QSize b = base.isValid() ? base : (minSize.isValid() ? minSize : QSize(0, 0));
        s.setWidth(b.width() + qMax(0, s.width() - b.width()) / inc.width() * inc.width());
        s.setHeight(b.height() + qMax(0, s.height() - b.height()) / inc.height() * inc.height());
        if (minSize.isValid()) {   // rounding to the increments must not go below the minimum size
            while (s.width() < minSize.width()) s.setWidth(s.width() + inc.width());
            while (s.height() < minSize.height()) s.setHeight(s.height() + inc.height());
        }
    }
    if (minSize.isValid()) s = s.expandedTo(minSize);
    if (maxSize.isValid()) s = s.boundedTo(maxSize);
    return s;
}

bool WindowManager::readHints(xcb_window_t win, SizeHints* h) const {
    *h = SizeHints();
    const QByteArray b = property(win, XCB_ATOM_WM_NORMAL_HINTS, XCB_ATOM_WM_SIZE_HINTS, 18);
    if (b.size() < 36) return false;
    const uint32_t* u = reinterpret_cast<const uint32_t*>(b.constData());
    const uint32_t flags = u[0];
    h->userPos = flags & 1;
    h->progPos = flags & 4;
    auto size = [](uint32_t w, uint32_t hh) { return w > 0 && hh > 0 && w < 16384 && hh < 16384 ? QSize(int(w), int(hh)) : QSize(); };
    if (flags & 16) h->minSize = size(u[5], u[6]);
    if (flags & 32) h->maxSize = size(u[7], u[8]);
    if (b.size() >= 4 * 17 && (flags & 64)) h->inc = size(u[9], u[10]);   // PResizeInc
    if (b.size() >= 4 * 17 && (flags & 256)) h->base = size(u[15], u[16]);   // PBaseSize
    if (b.size() >= 4 * 15 && (flags & 128)) {   // PAspect
        if (u[11] > 0 && u[12] > 0 && u[11] < 100000 && u[12] < 100000) { h->minAspectNum = int(u[11]); h->minAspectDen = int(u[12]); }
        if (u[13] > 0 && u[14] > 0 && u[13] < 100000 && u[14] < 100000) { h->maxAspectNum = int(u[13]); h->maxAspectDen = int(u[14]); }
    }
    if (h->minSize.isValid() && h->maxSize.isValid() && (h->maxSize.width() < h->minSize.width() || h->maxSize.height() < h->minSize.height())) h->maxSize = QSize();   // contradictory
    return (flags & (16 | 32 | 64 | 128)) != 0;   // (position flags do not count as limits)
}

// Limits for the container and frame windows (the frame's dimensions are added to the client area's limits)
void WindowManager::applyHints(Managed& m) {
    if (!m.sub || !m.container) return;
    const QSize deco = m.sub->size() - m.container->size();
    const SizeHints& h = m.hints;
    m.container->setMinimumSize(qMax(1, h.minSize.width()), qMax(1, h.minSize.height()));
    m.container->setMaximumSize(h.maxSize.isValid() ? h.maxSize : QSize(QWIDGETSIZE_MAX, QWIDGETSIZE_MAX));
    m.sub->setMinimumSize(h.minSize.isValid() ? h.minSize + deco : QSize(0, 0));
    m.sub->setMaximumSize(h.maxSize.isValid() ? h.maxSize + deco : QSize(QWIDGETSIZE_MAX, QWIDGETSIZE_MAX));
    // For dragging from the frame's edge: increments and aspect ratio (outer size -> client area -> back)
    if (auto* f = qobject_cast<WindowFrame*>(m.sub->widget())) {
        const xcb_window_t win = m.win;
        f->setConstrain(h.any() ? std::function<QSize(const QSize&)>([this, win](const QSize& outer) {
            Managed* mm = find(win);
            if (!mm || !mm->sub || !mm->container) return outer;
            const QSize d = mm->sub->size() - mm->container->size();
            return mm->hints.constrain(outer - d) + d;
        }) : std::function<QSize(const QSize&)>());
    }
}

// Full screen: the window is maximized, the frame hidden (QML frame) and the taskbar gets out of the way while the window is active
void WindowManager::setFullscreen(Managed& m, bool on) {
    if (!m.sub || m.fullscreen == on) return;
    m.fullscreen = on;
    if (auto* f = qobject_cast<WindowFrame*>(m.sub->widget())) f->setChrome(!on);
    if (on) {
        m.sub->show();
        zoomSub(m.sub, true, shell_->desktop(), true);   // full screen: the taskbar's area too
    } else {
        zoomSub(m.sub, false, shell_->desktop());
    }
    publishNetState(m);
    updateFullscreenMode();
}

// _NET_WM_STATE for the program's window: full screen and "always on top" (the program reads them, e.g. a menu choice's state)
void WindowManager::publishNetState(const Managed& m) {
    xcb_atom_t st[2];
    int n = 0;
    if (m.fullscreen) st[n++] = a_.stateFullscreen;
    if (m.sub && m.sub->property("pk_above").toBool()) st[n++] = a_.stateAbove;
    if (n) xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, m.win, a_.netWmState, kAtomAtom, 32, n, st);
    else xcb_delete_property(conn_, m.win, a_.netWmState);
    xcb_flush(conn_);
}

void WindowManager::noteAbove(FrameWindow* sub, bool on) {
    for (auto it = managed_.begin(); it != managed_.end(); ++it) {
        if (it->sub != sub) continue;
        publishNetState(*it);
        emit wmEvent(QJsonObject{{"event", "wm_window_above"}, {"xid", qint64(it->win)}, {"above", on}});
        return;
    }
}

void WindowManager::updateFullscreenMode() {
    Managed* active = findBySub(shell_->frames()->active());
    shell_->setFullscreenMode(active && active->fullscreen && active->sub && active->sub->isVisible() && !active->sub->isMinimized());
}

// The docks' edge reservations: the largest demand on each edge; Shell keeps clear of them and _NET_WORKAREA is published
void WindowManager::updateStruts() {
    int l = 0, r = 0, t = 0, b = 0;
    for (xcb_window_t dock : std::as_const(docks_)) {
        QByteArray v = property(dock, a_.strutPartial, XCB_ATOM_CARDINAL, 12);
        if (v.size() < 16) v = property(dock, a_.strut, XCB_ATOM_CARDINAL, 4);
        if (v.size() < 16) continue;
        const uint32_t* c = reinterpret_cast<const uint32_t*>(v.constData());
        l = qMax(l, int(qMin<uint32_t>(c[0], 4000)));
        r = qMax(r, int(qMin<uint32_t>(c[1], 4000)));
        t = qMax(t, int(qMin<uint32_t>(c[2], 4000)));
        b = qMax(b, int(qMin<uint32_t>(c[3], 4000)));
    }
    const QMargins m(l, t, r, b);
    if (m == struts_) return;
    struts_ = m;
    shell_->setScreenMargins(m);
    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, root_), nullptr);
    if (g) {
        const uint32_t wa[4] = {uint32_t(l), uint32_t(t), uint32_t(qMax(0, int(g->width) - l - r)), uint32_t(qMax(0, int(g->height) - t - b))};
        xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, root_, a_.workarea, kAtomCardinal, 32, 4, wa);
        freeReply(g);
    }
    xcb_flush(conn_);
}

// An attention request (urgency / _NET_WM_STATE_DEMANDS_ATTENTION): the taskbar button is highlighted until the window is activated
void WindowManager::setUrgent(Managed& m, bool on) {
    if (!m.sub || m.sub->property("pk_urgent").toBool() == on) return;
    if (on && m.sub == shell_->frames()->active() && m.sub->isVisible()) return;   // an active window does not need attention
    m.sub->setProperty("pk_urgent", on);
    shell_->refreshTaskbar();
}
