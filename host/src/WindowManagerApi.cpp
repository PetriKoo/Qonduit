#include "WmTrace.h"
#include <QJsonDocument>
#include "WindowManagerInternal.h"
#include <QDateTime>
#include <QCoreApplication>
#include <csignal>
#include <unistd.h>

// --- testing -------------------------------------------------------------------------------------

QJsonArray WindowManager::debugWindows() const { return windows(); }

bool WindowManager::debugClose(quint32 xid) {
    if (!managed_.contains(xid)) return false;
    requestClose(xid);
    return true;
}

bool WindowManager::debugActivate(quint32 xid) {
    if (!managed_.contains(xid)) return false;
    activate(xid);
    return true;
}

// --- windows, commands and rules (protocol chapter 12) ------------------------------------------

QJsonObject WindowManager::areaEvent() const {
    const QRect a = areaRect();
    return QJsonObject{{"event", "wm_area"}, {"x", a.x()}, {"y", a.y()}, {"width", a.width()}, {"height", a.height()}};
}

// The windows' work area: with several displays the primary display's work area (without the taskbar), otherwise the whole desktop
QRect WindowManager::areaRect() const {
    if (shell_->multiMonitor()) return QRect(shell_->desktop()->viewport()->mapFromGlobal(shell_->primaryWorkRect().topLeft()), shell_->primaryWorkRect().size());
    return QRect(QPoint(0, 0), shell_->desktop()->viewport()->size());
}

QPoint WindowManager::clientOffset(const Managed& m) const {
    return m.container && m.sub ? m.container->mapTo(m.sub, QPoint(0, 0)) : QPoint(0, 0);
}

QString WindowManager::stateOf(const Managed& m) const {
    if (!m.sub) return "normal";
    if (m.wsHidden) return m.hiddenState;   // a window on another workspace keeps its state
    if (m.sub->isMinimized() || m.sub->isHidden()) return "minimized";   // a minimized maximized window is minimized
    if (isZoomed(m.sub)) return "maximized";
    return "normal";
}

QJsonObject WindowManager::describe(const Managed& m) const {
    QRect r, frame;   // frame: the frame's edges around the client area (x=left, y=top, width=right, height=bottom)
    if (m.container) r = QRect(m.container->mapTo(shell_->desktop()->viewport(), QPoint(0, 0)), m.container->size());
    if (m.container && m.sub) {
        const QPoint off = clientOffset(m);
        frame = QRect(off.x(), off.y(), m.sub->width() - m.container->width() - off.x(), m.sub->height() - m.container->height() - off.y());
    }
    return QJsonObject{{"xid", qint64(m.win)}, {"title", m.sub ? m.sub->windowTitle() : m.title}, {"class", m.wmClass},
                       {"instance", m.wmInstance}, {"type", m.type}, {"x", r.x()}, {"y", r.y()}, {"width", r.width()},
                       {"height", r.height()}, {"state", stateOf(m)}, {"visible", m.sub && !m.wsHidden && m.sub->isVisible()},
                       {"workspace", m.workspace},
                       {"frame", QJsonObject{{"left", frame.x()}, {"top", frame.y()}, {"right", frame.width()}, {"bottom", frame.height()}}},
                       {"decorated", m.sub && (m.sub->property("pk_framed").toBool() || !(m.sub->windowFlags() & Qt::FramelessWindowHint))},
                       {"taskbar", m.sub && !m.sub->property("pk_skip_taskbar").toBool()},
                       {"urgent", m.sub && m.sub->property("pk_urgent").toBool()}, {"fullscreen", m.fullscreen},
                       {"above", m.sub && m.sub->property("pk_above").toBool()},
                       {"min_size", m.hints.minSize.isValid() ? QJsonArray({m.hints.minSize.width(), m.hints.minSize.height()}) : QJsonArray()},
                       {"max_size", m.hints.maxSize.isValid() ? QJsonArray({m.hints.maxSize.width(), m.hints.maxSize.height()}) : QJsonArray()},
                       {"resize_inc", m.hints.inc.isValid() ? QJsonArray({m.hints.inc.width(), m.hints.inc.height()}) : QJsonArray()},
                       {"active", m.sub && m.sub == shell_->frames()->active()}};
}

QJsonArray WindowManager::windows() const {
    QJsonArray list;
    for (xcb_window_t win : order_) {
        auto it = managed_.constFind(win);
        if (it != managed_.constEnd() && it->sub) list.append(describe(*it));
    }
    return list;
}

void WindowManager::watchState(const Managed& m) {
    const xcb_window_t win = m.win;
    connect(m.sub, &FrameWindow::windowStateChanged, this, [this, win] {
        Managed* mm = find(win);
        if (!mm) return;
        QTimer::singleShot(0, this, [this, win] {   // Shell hides a minimized window only after this
            Managed* x = find(win);
            if (!x) return;
            updateFullscreenMode();
            const QString now = stateOf(*x);
            if (now == x->lastState) return;
            x->lastState = now;
            emit wmEvent(QJsonObject{{"event", "wm_window_state"}, {"xid", qint64(win)}, {"state", now}});
        });
    });
}

bool WindowManager::activateWindow(quint32 xid) {
    if (!managed_.contains(xid)) return false;
    activate(xid);
    return true;
}

bool WindowManager::closeWindow(quint32 xid) {
    if (!managed_.contains(xid)) return false;
    requestClose(xid);
    return true;
}

bool WindowManager::moveResize(quint32 xid, const QJsonObject& g, QString* error) {
    Managed* m = find(xid);
    if (!m || !m->sub) {
        if (error) *error = "window not found";
        return false;
    }
    int v[4] = {0, 0, 0, 0};
    bool has[4] = {false, false, false, false};
    static const char* const keys[4] = {"x", "y", "width", "height"};
    for (int i = 0; i < 4; ++i) {
        if (!g.contains(keys[i])) continue;
        const QJsonValue val = g.value(keys[i]);
        if (!val.isDouble() || val.toDouble() != int(val.toDouble()) || qAbs(val.toDouble()) > 32000 || (i >= 2 && val.toInt() < 50)) {
            if (error) *error = QString("%1: must be an integer (width and height at least 50)").arg(keys[i]);
            return false;
        }
        v[i] = val.toInt();
        has[i] = true;
    }
    if (m->sub->property("pk_zoomed").toBool()) zoomSub(m->sub, false, shell_->desktop());   // the command sets the size: out of filling the display
    if (!m->sub->isVisible() || m->sub->isMaximized() || m->sub->isMinimized()) m->sub->showNormal();
    const QSize deco = m->sub->size() - m->container->size();
    if (has[2] || has[3]) {
        const QSize cur = m->container->size();
        const QSize want = m->hints.clamp(QSize(has[2] ? v[2] : cur.width(), has[3] ? v[3] : cur.height()));   // only the limits
        m->sub->setProperty("pk_wm_resize", QDateTime::currentMSecsSinceEpoch());   // the command decides the size (WindowManager::scheduleClientSizeCheck)
        m->sub->resize(want + deco);
    }
    if (has[0] || has[1]) {
        const QPoint cur = m->container->mapTo(shell_->desktop()->viewport(), QPoint(0, 0));
        m->sub->move(QPoint(has[0] ? v[0] : cur.x(), has[1] ? v[1] : cur.y()) - clientOffset(*m));
    }
    return true;
}

bool WindowManager::setState(quint32 xid, const QString& state, QString* error) {
    Managed* m = find(xid);
    if (!m || !m->sub) {
        if (error) *error = "window not found";
        return false;
    }
    if (state == "normal") {
        zoomSub(m->sub, false, shell_->desktop());
        m->sub->show();
    } else if (state == "maximized") {
        m->sub->show();
        zoomSub(m->sub, true, shell_->desktop());
    } else if (state == "minimized") {
        m->sub->showMinimized();
    } else {
        if (error) *error = "state: normal, maximized or minimized";
        return false;
    }
    return true;
}

bool WindowManager::setRules(QObject* owner, const QJsonArray& rules, QString* error) {
    static const QStringList kPlaces{"cascade", "center", "client", "top_left", "top_right", "bottom_left", "bottom_right"};
    static const QStringList kStates{"normal", "maximized", "minimized", "fullscreen"};
    static const QStringList kKeys{"match", "place", "x", "y", "width", "height", "state", "decorated", "taskbar", "workspace"};
    if (rules.size() > 500) {
        if (error) *error = "at most 500 rules";
        return false;
    }
    QList<Rule> parsed;
    auto fail = [&](int i, const QString& msg) {
        if (error) *error = QString("rule %1: %2").arg(i + 1).arg(msg);
        return false;
    };
    auto intField = [](const QJsonObject& o, const char* key, int min, int max, int* out, bool* ok) {
        if (!o.contains(key)) return false;
        const QJsonValue v = o.value(key);
        if (!v.isDouble() || v.toDouble() != int(v.toDouble()) || v.toInt() < min || v.toInt() > max) {
            *ok = false;
            return false;
        }
        *out = v.toInt();
        return true;
    };
    for (int i = 0; i < rules.size(); ++i) {
        if (!rules[i].isObject()) return fail(i, "must be an object");
        const QJsonObject o = rules[i].toObject();
        for (auto it = o.begin(); it != o.end(); ++it) if (!kKeys.contains(it.key())) return fail(i, "unknown field " + it.key());
        Rule r;
        if (o.contains("match")) {
            if (!o.value("match").isObject()) return fail(i, "match: must be an object");
            const QJsonObject mt = o.value("match").toObject();
            for (auto it = mt.begin(); it != mt.end(); ++it) {
                if (it.key() != "class" && it.key() != "title_contains" && it.key() != "type") return fail(i, "match: unknown condition " + it.key());
                if (!it.value().isString()) return fail(i, "match." + it.key() + ": must be a string");
            }
            r.cls = mt.value("class").toString().toLower();
            r.titleContains = mt.value("title_contains").toString().toLower();
            r.type = mt.value("type").toString();
            if (!r.type.isEmpty() && r.type != "normal" && r.type != "dialog" && r.type != "splash" && r.type != "notification") return fail(i, "match.type: normal, dialog, splash or notification");
        }
        if (o.contains("place")) {
            r.place = o.value("place").toString();
            if (!o.value("place").isString() || !kPlaces.contains(r.place)) return fail(i, "place: " + kPlaces.join(", "));
        }
        if (o.contains("state")) {
            r.state = o.value("state").toString();
            if (!o.value("state").isString() || !kStates.contains(r.state)) return fail(i, "state: " + kStates.join(", "));
        }
        bool ok = true;
        const bool hx = intField(o, "x", -32000, 32000, &r.x, &ok), hy = intField(o, "y", -32000, 32000, &r.y, &ok);
        if (hx != hy) return fail(i, "x and y are given together");
        r.hasPos = hx && hy;
        intField(o, "width", 50, 16384, &r.width, &ok);
        intField(o, "height", 50, 16384, &r.height, &ok);
        if (!ok) return fail(i, "x, y, width and height must be integers in the allowed range (width and height ≥ 50)");
        int ws = -2;
        bool wsOk = true;
        if (intField(o, "workspace", -1, 15, &ws, &wsOk)) r.workspace = ws;
        if (!wsOk) return fail(i, "workspace: an integer -1–15 (-1 = all workspaces)");
        for (const char* key : {"decorated", "taskbar"}) {
            if (!o.contains(key)) continue;
            if (!o.value(key).isBool()) return fail(i, QString("%1: must be a boolean").arg(key));
            (QByteArray(key) == "decorated" ? r.decorated : r.taskbar) = o.value(key).toBool() ? 1 : 0;
        }
        parsed << r;
    }
    if (wmTraceOn()) wmTrace(QString("WM rules set: %1 (%2)").arg(parsed.size()).arg(QJsonDocument(rules).toJson(QJsonDocument::Compact).left(300).constData()));
    removeRules(owner);
    if (!parsed.isEmpty()) layers_.prepend(Layer{owner, parsed});
    return true;
}

void WindowManager::removeRules(QObject* owner) {
    for (int i = layers_.size() - 1; i >= 0; --i) if (layers_[i].owner == owner) layers_.removeAt(i);
}

WindowManager::Effective WindowManager::effective(const Managed& m) const {
    Effective e;
    if (m.type == "notification") { e.decorated = false; e.taskbar = false; e.place = "client"; }   // notification: by default frameless, not in the taskbar, at the requested position (the rules override)
    bool place = false, state = false, pos = false, w = false, h = false, deco = false, tb = false, wsSet = false;
    const QString cls = m.wmClass.toLower(), inst = m.wmInstance.toLower(), title = m.title.toLower();
    for (const Layer& layer : layers_) {
        for (const Rule& r : layer.rules) {
            if (!r.cls.isEmpty() && r.cls != cls && r.cls != inst) continue;
            if (!r.titleContains.isEmpty() && !title.contains(r.titleContains)) continue;
            if (!r.type.isEmpty() && r.type != m.type) continue;
            if (!place && !r.place.isEmpty()) { e.place = r.place; place = true; }
            if (!state && !r.state.isEmpty()) { e.state = r.state; state = true; }
            if (!pos && r.hasPos) { e.hasPos = true; e.x = r.x; e.y = r.y; pos = true; }
            if (!w && r.width > 0) { e.width = r.width; w = true; }
            if (!h && r.height > 0) { e.height = r.height; h = true; }
            if (!deco && r.decorated >= 0) { e.decorated = r.decorated == 1; deco = true; }
            if (!tb && r.taskbar >= 0) { e.taskbar = r.taskbar == 1; tb = true; }
            if (!wsSet && r.workspace != -2) { e.workspace = r.workspace; wsSet = true; }
        }
    }
    return e;
}

// Forced close (Openbox's "Kill"): XKillClient cuts the program's X connection, which ends most programs. A hung program can stay
// alive without a display connection, so its process (_NET_WM_PID) is ended with SIGKILL if it still exists after 1.5 seconds.
// The process is not touched unless the window is from this machine (WM_CLIENT_MACHINE), the id is sensible and it is not Qonduit itself or its parent.
bool WindowManager::killWindow(quint32 xid, QString* error) {
    Managed* m = find(xid);
    if (!m) {
        if (error) *error = "window not found";
        return false;
    }
    qint64 pid = 0;
    const QByteArray pidProp = property(xid, a_.netWmPid, XCB_ATOM_CARDINAL, 1);
    if (pidProp.size() >= 4) pid = *reinterpret_cast<const uint32_t*>(pidProp.constData());
    const QByteArray machine = property(xid, XCB_ATOM_WM_CLIENT_MACHINE, kAtomString, 256);
    char host[256] = {};
    gethostname(host, sizeof host - 1);
    const bool local = !machine.isEmpty() && QByteArray(machine).split('\0').value(0) == QByteArray(host);
    xcb_kill_client(conn_, xid);
    xcb_flush(conn_);
    if (local && pid > 1 && pid != QCoreApplication::applicationPid() && pid != getppid()) {
        QTimer::singleShot(1500, this, [pid] {
            if (::kill(pid_t(pid), 0) == 0) ::kill(pid_t(pid), SIGKILL);   // still exists: end it (EPERM if the process is not the user's)
        });
    }
    return true;
}
