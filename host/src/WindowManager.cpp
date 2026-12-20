#include "WindowManagerInternal.h"
#include <QDateTime>
#include "Theme.h"
#include "WmTrace.h"
#include <QProcess>
#include <cstring>
#include <xcb/xcbext.h>
#include <sys/uio.h>
#include <vector>
#include <QFile>

WindowManager::WindowManager(Shell* shell, QObject* parent) : QObject(parent), shell_(shell) {}

WindowManager::~WindowManager() {
    if (!conn_) return;
    // Cleanup: return the managed windows to the root, so they are not destroyed with their frames
    for (const Managed& m : std::as_const(managed_)) xcb_reparent_window(conn_, m.win, root_, 0, 0);
    xcb_flush(conn_);
    xcb_disconnect(conn_);
}

xcb_atom_t WindowManager::atom(const char* name) {
    xcb_intern_atom_reply_t* r = xcb_intern_atom_reply(conn_, xcb_intern_atom(conn_, 0, uint16_t(strlen(name)), name), nullptr);
    const xcb_atom_t a = r ? r->atom : xcb_atom_t(XCB_ATOM_NONE);
    freeReply(r);
    return a;
}

bool WindowManager::start(QString* reason) {
    if (QGuiApplication::platformName() != "xcb") {
        if (reason) *reason = "not an X11 environment";
        return false;
    }
    int screenNum = 0;
    xcb_connection_t* c = xcb_connect(nullptr, &screenNum);
    if (!c || xcb_connection_has_error(c)) {
        if (reason) *reason = "could not connect to the X server";
        if (c) xcb_disconnect(c);
        return false;
    }
    const xcb_setup_t* setup = xcb_get_setup(c);
    xcb_screen_iterator_t it = xcb_setup_roots_iterator(setup);
    for (int i = 0; i < screenNum; ++i) xcb_screen_next(&it);
    const xcb_window_t root = it.data->root;

    // Only one client can select SubstructureRedirect: an error means a window manager already exists
    const uint32_t mask = XCB_EVENT_MASK_SUBSTRUCTURE_REDIRECT | XCB_EVENT_MASK_SUBSTRUCTURE_NOTIFY;
    xcb_void_cookie_t cookie = xcb_change_window_attributes_checked(c, root, XCB_CW_EVENT_MASK, &mask);
    if (xcb_generic_error_t* err = xcb_request_check(c, cookie)) {
        freeReply(err);
        if (reason) *reason = "another window manager is running";
        xcb_disconnect(c);
        return false;
    }
    conn_ = c;
    root_ = root;

    a_.protocols = atom("WM_PROTOCOLS");
    a_.deleteWindow = atom("WM_DELETE_WINDOW");
    a_.takeFocus = atom("WM_TAKE_FOCUS");
    a_.wmState = atom("WM_STATE");
    a_.netWmName = atom("_NET_WM_NAME");
    a_.utf8 = atom("UTF8_STRING");
    a_.netWmPid = atom("_NET_WM_PID");
    a_.supported = atom("_NET_SUPPORTED");
    a_.supportingCheck = atom("_NET_SUPPORTING_WM_CHECK");
    a_.clientList = atom("_NET_CLIENT_LIST");
    a_.activeWindow = atom("_NET_ACTIVE_WINDOW");
    a_.closeWindow = atom("_NET_CLOSE_WINDOW");
    a_.numberOfDesktops = atom("_NET_NUMBER_OF_DESKTOPS");
    a_.currentDesktop = atom("_NET_CURRENT_DESKTOP");
    a_.windowType = atom("_NET_WM_WINDOW_TYPE");
    a_.typeDock = atom("_NET_WM_WINDOW_TYPE_DOCK");
    a_.typeDesktop = atom("_NET_WM_WINDOW_TYPE_DESKTOP");
    a_.wmChangeState = atom("WM_CHANGE_STATE");
    a_.typeDialog = atom("_NET_WM_WINDOW_TYPE_DIALOG");
    a_.typeSplash = atom("_NET_WM_WINDOW_TYPE_SPLASH");
    a_.typeNotification = atom("_NET_WM_WINDOW_TYPE_NOTIFICATION");
    a_.netWmDesktop = atom("_NET_WM_DESKTOP");
    a_.strutPartial = atom("_NET_WM_STRUT_PARTIAL");
    a_.strut = atom("_NET_WM_STRUT");
    a_.workarea = atom("_NET_WORKAREA");
    a_.netWmState = atom("_NET_WM_STATE");
    a_.stateFullscreen = atom("_NET_WM_STATE_FULLSCREEN");
    a_.stateAbove = atom("_NET_WM_STATE_ABOVE");
    a_.frameExtents = atom("_NET_FRAME_EXTENTS");
    a_.requestFrameExtents = atom("_NET_REQUEST_FRAME_EXTENTS");
    a_.stateDemands = atom("_NET_WM_STATE_DEMANDS_ATTENTION");
    a_.stateMaxVert = atom("_NET_WM_STATE_MAXIMIZED_VERT");
    a_.stateMaxHorz = atom("_NET_WM_STATE_MAXIMIZED_HORZ");
    a_.trayOpcode = atom("_NET_SYSTEM_TRAY_OPCODE");
    a_.manager = atom("MANAGER");
    a_.xembed = atom("_XEMBED");
    a_.xembedInfo = atom("_XEMBED_INFO");
    a_.trayOrientation = atom("_NET_SYSTEM_TRAY_ORIENTATION");

    // EWMH: the check window, supported features and one workspace
    check_ = xcb_generate_id(conn_);
    const uint32_t ovr = 1;
    xcb_create_window(conn_, XCB_COPY_FROM_PARENT, check_, root_, -10, -10, 1, 1, 0, XCB_WINDOW_CLASS_INPUT_ONLY, XCB_COPY_FROM_PARENT,
                      XCB_CW_OVERRIDE_REDIRECT, &ovr);
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, root_, a_.supportingCheck, kAtomWindow, 32, 1, &check_);
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, check_, a_.supportingCheck, kAtomWindow, 32, 1, &check_);
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, check_, a_.netWmName, a_.utf8, 8, 7, "Qonduit");
    const xcb_atom_t supported[] = {a_.supportingCheck, a_.clientList, a_.activeWindow, a_.closeWindow, a_.numberOfDesktops, a_.currentDesktop, a_.netWmDesktop, a_.frameExtents};
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, root_, a_.supported, kAtomAtom, 32, 8, supported);
    wsNames_ = QStringList{QString()};
    publishWorkspaces();
    publishClientList();
    xcb_flush(conn_);

    notifier_ = new QSocketNotifier(xcb_get_file_descriptor(conn_), QSocketNotifier::Read, this);
    connect(notifier_, &QSocketNotifier::activated, this, &WindowManager::drain);
    // xcb buffers events that arrive during a synchronous request (xcb_get_property_reply etc.): the file descriptor then no longer
    // becomes active and the event would stay in the queue. A slow safety timer empties the queue.
    auto* safety = new QTimer(this);
    safety->setInterval(40);
    connect(safety, &QTimer::timeout, this, &WindowManager::drain);
    safety->start();
    connect(shell_->frames(), &FrameRegistry::activated, this, [this](FrameWindow* sub) { subActivated(sub); });
    connect(shell_, &Shell::closingDown, this, &WindowManager::releaseAll);
    connect(shell_, &Shell::workspaceRequested, this, [this](int i) { switchWorkspace(i); });
    shell_->desktop()->viewport()->installEventFilter(this);   // a change of the desktop area's size -> wm_area
    adoptExisting();
    return true;
}

// Shutdown: programs' windows are returned to the root before the frames are closed (otherwise they would be destroyed with their frames)
void WindowManager::releaseAll() {
    if (releasing_ || !conn_) return;
    releasing_ = true;
    for (const Managed& m : std::as_const(managed_)) xcb_reparent_window(conn_, m.win, root_, 0, 0);
    xcb_flush(conn_);
}

void WindowManager::drain() {
    while (xcb_generic_event_t* ev = xcb_poll_for_event(conn_)) {
        handle(ev);
        freeReply(ev);
    }
    if (xcb_connection_has_error(conn_)) {   // the X server closed: no more management
        notifier_->setEnabled(false);
        return;
    }
    xcb_flush(conn_);
}

void WindowManager::handle(xcb_generic_event_t* ev) {
    if (wmTraceOn()) traceEvent(ev);
    switch (ev->response_type & 0x7f) {
    case XCB_MAP_REQUEST: onMapRequest(reinterpret_cast<xcb_map_request_event_t*>(ev)->window); break;
    case XCB_CONFIGURE_REQUEST: onConfigureRequest(reinterpret_cast<xcb_configure_request_event_t*>(ev)); break;
    case XCB_CONFIGURE_NOTIFY: {
        // The program resized its own window itself (the ConfigureRequest of a window moved into a frame does not reach us): the frame follows it
        auto* c = reinterpret_cast<xcb_configure_notify_event_t*>(ev);
        if (!(ev->response_type & 0x80) && c->event == c->window && find(c->window)) {
            scheduleClientSizeCheck(c->window);
            scheduleConfigureNotify(c->window);   // the real notice gives the position (0, 0) inside the frame: the real (root) position follows it
        }
        break;
    }
    case XCB_DESTROY_NOTIFY: {
        const xcb_window_t gone = reinterpret_cast<xcb_destroy_notify_event_t*>(ev)->window;
        if (trayIcons_.removeOne(gone)) { argbIcons_.remove(gone); damages_.remove(gone); emit trayIconGone(gone); }
        else if (docks_.removeOne(gone)) updateStruts();
        else unmanage(gone, false);
        break;
    }
    case XCB_UNMAP_NOTIFY:
        // Only the client's own (synthetic) UnmapNotify means hiding the window (withdraw); Qt's own hidings
        // (minimizing) come as real events and must not remove the window
        if (ev->response_type & 0x80) onSyntheticUnmap(reinterpret_cast<xcb_unmap_notify_event_t*>(ev)->window);
        break;
    case XCB_PROPERTY_NOTIFY: {
        auto* p = reinterpret_cast<xcb_property_notify_event_t*>(ev);
        onProperty(p->window, p->atom);
        break;
    }
    case XCB_KEY_PRESS: {
        auto* k = reinterpret_cast<xcb_key_press_event_t*>(ev);
        onKeyPress(k->detail, k->state);
        break;
    }
    case XCB_CLIENT_MESSAGE: onClientMessage(reinterpret_cast<xcb_client_message_event_t*>(ev)); break;
    case XCB_BUTTON_PRESS: {
        auto* b = reinterpret_cast<xcb_button_press_event_t*>(ev);
        onButtonPress(b->event, b->time);
        break;
    }
    default:
        if (damageBase_ && (ev->response_type & 0x7f) == damageBase_) {   // DamageNotify: the content of an ARGB icon changed
            const auto* de = reinterpret_cast<const DamageNotifyEvent*>(ev);
            if (argbIcons_.contains(de->drawable)) {
                if (damages_.contains(de->drawable)) g_ext.damageSubtract(conn_, damages_.value(de->drawable), 0, 0);
                grabIconImage(de->drawable);
            }
        }
        break;   // errors too (response_type 0): the window was already gone, no harm
    }
}

// --- helper functions ---------------------------------------------------------------------------------

QByteArray WindowManager::property(xcb_window_t win, xcb_atom_t prop, xcb_atom_t type, uint32_t longs) const {
    xcb_get_property_reply_t* r = xcb_get_property_reply(conn_, xcb_get_property(conn_, 0, win, prop, type, 0, longs), nullptr);
    if (!r) return {};
    const QByteArray out(static_cast<const char*>(xcb_get_property_value(r)), xcb_get_property_value_length(r));
    freeReply(r);
    return out;
}

QString WindowManager::readTitle(xcb_window_t win) const {
    QByteArray b = property(win, a_.netWmName, a_.utf8);
    if (!b.isEmpty()) return QString::fromUtf8(b);
    b = property(win, XCB_ATOM_WM_NAME, XCB_ATOM_ANY);
    return QString::fromLatin1(b);
}

QList<xcb_atom_t> WindowManager::atomList(xcb_window_t win, xcb_atom_t prop) const {
    const QByteArray b = property(win, prop, kAtomAtom);
    QList<xcb_atom_t> out;
    for (qsizetype i = 0; i + 4 <= b.size(); i += 4) out << *reinterpret_cast<const xcb_atom_t*>(b.constData() + i);
    return out;
}

bool WindowManager::isOwn(xcb_window_t win) const {
    const QByteArray b = property(win, a_.netWmPid, kAtomCardinal, 1);
    return b.size() >= 4 && *reinterpret_cast<const uint32_t*>(b.constData()) == uint32_t(::getpid());
}

WindowManager::Managed* WindowManager::find(xcb_window_t win) {
    auto it = managed_.find(win);
    return it == managed_.end() ? nullptr : &it.value();
}

WindowManager::Managed* WindowManager::findBySub(FrameWindow* sub) {
    if (!sub) return nullptr;
    for (Managed& m : managed_) if (m.sub == sub) return &m;
    return nullptr;
}

void WindowManager::publishClientList() {
    QList<xcb_window_t> list = order_;
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, root_, a_.clientList, kAtomWindow, 32, uint32_t(list.size()), list.constData());
}

// --- management ------------------------------------------------------------------------------------

void WindowManager::adoptExisting() {
    xcb_query_tree_reply_t* tree = xcb_query_tree_reply(conn_, xcb_query_tree(conn_, root_), nullptr);
    if (!tree) return;
    const xcb_window_t* kids = xcb_query_tree_children(tree);
    for (int i = 0; i < xcb_query_tree_children_length(tree); ++i) {
        xcb_get_window_attributes_reply_t* at = xcb_get_window_attributes_reply(conn_, xcb_get_window_attributes(conn_, kids[i]), nullptr);
        const bool take = at && !at->override_redirect && at->map_state == XCB_MAP_STATE_VIEWABLE && !isOwn(kids[i]) && kids[i] != check_;
        freeReply(at);
        if (take) manage(kids[i]);
    }
    freeReply(tree);
}

// A synthetic UnmapNotify is sent both by a program that hides its window (withdraw) and by Qt when it hides
// a foreign window for a moment itself (e.g. maximizing). The difference: a real withdraw leaves the window unmapped although the frame is visible.
void WindowManager::onSyntheticUnmap(xcb_window_t win) {
    if (!find(win)) return;
    QTimer::singleShot(300, this, [this, win] {
        Managed* m = find(win);
        if (!m || !m->container || !m->sub || !m->sub->isVisible() || m->sub->isMinimized()) return;   // Qt hid it itself
        xcb_get_window_attributes_reply_t* at = xcb_get_window_attributes_reply(conn_, xcb_get_window_attributes(conn_, win), nullptr);
        const bool mapped = at && at->map_state != XCB_MAP_STATE_UNMAPPED;
        const bool gone = !at;
        freeReply(at);
        if (gone) return;   // DestroyNotify handles it
        if (!mapped) unmanage(win, true);
    });
}

void WindowManager::onMapRequest(xcb_window_t win) {
    if (trayIcons_.contains(win)) { xcb_map_window(conn_, win); return; }   // XEmbed icon: not a managed window
    if (find(win)) {
        if (wmTraceOn()) wmTrace(QString("WM→X MapWindow %1 (already managed)").arg(winLabel(win)));
        xcb_map_window(conn_, win);
        return;
    }
    if (isOwn(win)) {   // Qonduit's own windows (dialogs): as they are
        if (wmTraceOn()) wmTrace(QString("WM→X MapWindow 0x%1 (Qonduit's own window)").arg(win, 0, 16));
        xcb_map_window(conn_, win);
        return;
    }
    const QList<xcb_atom_t> types = atomList(win, a_.windowType);
    if (types.contains(a_.typeDock) || types.contains(a_.typeDesktop)) {   // panels and backgrounds are not windows
        if (types.contains(a_.typeDock) && !docks_.contains(win)) {   // the edges a dock reserves (strut) shrink the desktop area
            docks_.append(win);
            const uint32_t em = XCB_EVENT_MASK_STRUCTURE_NOTIFY | XCB_EVENT_MASK_PROPERTY_CHANGE;
            xcb_change_window_attributes(conn_, win, XCB_CW_EVENT_MASK, &em);
            updateStruts();
        }
        xcb_map_window(conn_, win);
        return;
    }
    manage(win);
}

void WindowManager::manage(xcb_window_t win) {
    if (find(win)) return;
    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, win), nullptr);
    if (!g) return;   // already gone
    QSize size(qBound(120, int(g->width), 8192), qBound(60, int(g->height), 8192));
    const QPoint requested(g->x, g->y);   // the position the program asked for (root coordinates)
    freeReply(g);

    SizeHints hintData;   // read before Qt gets to rewrite the window's hints
    readHints(win, &hintData);
    if (wmTraceOn()) {
        QStringList types;
        for (xcb_atom_t t : atomList(win, a_.windowType)) types << atomName(t);
        QStringList protos;
        for (xcb_atom_t t : atomList(win, a_.protocols)) protos << atomName(t);
        QStringList states;
        for (xcb_atom_t t : atomList(win, a_.netWmState)) states << atomName(t);
        const QByteArray transient = property(win, XCB_ATOM_WM_TRANSIENT_FOR, kAtomWindow, 1);
        wmTrace(QString("WM manage START 0x%1: requested %2x%3 position %4,%5 | types=[%6] protocols=[%7] _NET_WM_STATE=[%8] transient_for=%9 | WM_NORMAL_HINTS: min=%10x%11 max=%12x%13 step=%14x%15 base=%16x%17")
                    .arg(win, 0, 16).arg(size.width()).arg(size.height()).arg(requested.x()).arg(requested.y()).arg(types.join(','), protos.join(','), states.join(','))
                    .arg(transient.isEmpty() ? QString("none") : QString("0x%1").arg(*reinterpret_cast<const uint32_t*>(transient.constData()), 0, 16))
                    .arg(hintData.minSize.width()).arg(hintData.minSize.height()).arg(hintData.maxSize.width()).arg(hintData.maxSize.height())
                    .arg(hintData.inc.width()).arg(hintData.inc.height()).arg(hintData.base.width()).arg(hintData.base.height()));
    }
    QWindow* foreign = QWindow::fromWinId(win);
    if (!foreign) {
        xcb_map_window(conn_, win);
        return;
    }
    {   // Before the program has painted its window, the empty area would show old content (wallpaper or the frame's color): a neutral background color, as in an ordinary window
        const uint32_t bg = Theme::instance().color("panel_bg").rgb() & 0xFFFFFF;
        xcb_change_window_attributes(conn_, win, XCB_CW_BACK_PIXEL, &bg);
    }
    Managed m;
    m.win = win;
    m.managedAtMs = QDateTime::currentMSecsSinceEpoch();
    m.title = readTitle(win);
    const QByteArray cls = property(win, XCB_ATOM_WM_CLASS, kAtomString, 256);
    const QList<QByteArray> parts = cls.split('\0');
    m.wmInstance = parts.size() > 0 ? QString::fromLatin1(parts[0]) : QString();
    m.wmClass = parts.size() > 1 ? QString::fromLatin1(parts[1]) : QString();
    for (xcb_atom_t p : atomList(win, a_.protocols)) {
        if (p == a_.deleteWindow) m.deleteSupported = true;
        if (p == a_.takeFocus) m.takeFocus = true;
    }
    if (!property(win, XCB_ATOM_WM_TRANSIENT_FOR, kAtomWindow, 1).isEmpty() || atomList(win, a_.windowType).contains(a_.typeDialog)) m.type = "dialog";
    if (atomList(win, a_.windowType).contains(a_.typeNotification)) m.type = "notification";   // notification: without a frame, taskbar button and focus, at the requested position
    if (atomList(win, a_.windowType).contains(a_.typeSplash)) m.type = "splash";   // splash image: the rules (type="splash") give it a position and no frame
    // The client's destruction, hiding and title changes come to this connection
    const uint32_t em = XCB_EVENT_MASK_STRUCTURE_NOTIFY | XCB_EVENT_MASK_PROPERTY_CHANGE;
    xcb_change_window_attributes(conn_, win, XCB_CW_EVENT_MASK, &em);
    const uint32_t wmState[2] = {1 /* NormalState */, 0};
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, win, a_.wmState, a_.wmState, 32, 2, wmState);

    m.hints = hintData;
    const bool wantFullscreen = atomList(win, a_.netWmState).contains(a_.stateFullscreen);
    const bool wantAbove = atomList(win, a_.netWmState).contains(a_.stateAbove);   // the program asks for "always on top" (e.g. a media player)

    // The rules (chapter 12.3) decide the size, position, state, frame and taskbar button
    const Effective e = effective(m);
    if (wmTraceOn()) wmTrace(QString("WM rules: type=%1 layers=%2 place=%3 frame=%4 taskbar=%5 rules=%6").arg(m.type).arg(layers_.size()).arg(e.place).arg(e.decorated).arg(e.taskbar).arg(layers_.isEmpty() ? 0 : layers_[0].rules.size()));
    m.workspace = e.workspace == -2 ? wsCurrent_ : qMin(e.workspace, wsCount_ - 1);
    const QRect area = areaRect();
    if (e.width > 0) size.setWidth(e.width);
    if (e.height > 0) size.setHeight(e.height);
    const bool fullscreen = e.state == "fullscreen";
    const bool decorated = e.decorated && !fullscreen;
    size = size.boundedTo(area.size()).expandedTo(QSize(50, 50));
    size = m.hints.clamp(size);   // the program's own limits (WM_NORMAL_HINTS)

    auto* content = new QWidget;
    auto* lay = new QVBoxLayout(content);
    lay->setContentsMargins(0, 0, 0, 0);
    QWidget* container = QWidget::createWindowContainer(foreign, content);
    container->setMinimumSize(1, 1);
    lay->addWidget(container);

    FrameWindow* sub = shell_->addWindow(content, m.title.isEmpty() ? m.wmClass : m.title, size, decorated, e.taskbar, true, m.type != "notification");   // a notification does not take the focus
    const QSize deco = sub->size() - content->size();   // the frame and the title bar in addition to the client
    sub->resize(size + deco);
    m.sub = sub;
    m.container = container;
    publishFrameExtents(m);   // before mapping: the program reads them as soon as the window becomes visible
    applyHints(m);
    const QPoint off = clientOffset(m);
    if (e.hasPos) {
        sub->move(QPoint(e.x, e.y) - off);
    } else if (e.place == "center") {
        sub->move(area.topLeft() + QPoint((area.width() - size.width()) / 2, (area.height() - size.height()) / 2) - off);
    } else if (e.place == "top_left") {
        sub->move(area.topLeft() - off);
    } else if (e.place == "top_right") {
        sub->move(area.topLeft() + QPoint(area.width() - size.width(), 0) - off);
    } else if (e.place == "bottom_left") {
        sub->move(area.topLeft() + QPoint(0, area.height() - size.height()) - off);
    } else if (e.place == "bottom_right") {
        sub->move(area.topLeft() + QPoint(area.width() - size.width(), area.height() - size.height()) - off);
    } else if (e.place == "client") {
        const QPoint local = shell_->desktop()->viewport()->mapFromGlobal(requested);
        sub->move(local - off);
    } else if (m.hints.userPos || (m.hints.progPos && !requested.isNull())) {   // PPosition alone at 0,0 usually means "no position" (e.g. Java)
        // The program (or the user's command line) has set the position (USPosition/PPosition): it is respected; cascading is only a fallback.
        // Clamped so that the title bar and part of the window stay in the work area
        QPoint pos = requested;
        pos.setX(qBound(area.left() - size.width() + 100, pos.x(), area.right() - 100));
        pos.setY(qBound(area.top() + off.y(), pos.y(), area.bottom() - 40));
        sub->move(shell_->desktop()->viewport()->mapFromGlobal(pos) - off);
    }   // otherwise: cascading (Shell::addWindow)
    if (e.state == "maximized") {
        zoomSub(sub, true, shell_->desktop());
    } else if (e.state == "minimized") {
        sub->showMinimized();
    }
    sub->installEventFilter(this);
    if (wmTraceOn()) wmTrace(QString("WM manage DONE 0x%1: target client area %2x%3, frame extra size (deco) %4x%5, frame %6x%7 at %8,%9, container %10x%11 | edges left=%12 top=%13")
                                 .arg(win, 0, 16).arg(size.width()).arg(size.height()).arg(deco.width()).arg(deco.height()).arg(sub->width()).arg(sub->height()).arg(sub->x()).arg(sub->y())
                                 .arg(container->width()).arg(container->height()).arg(off.x()).arg(off.y()));
    managed_.insert(win, m);
    order_ << win;
    publishClientList();
    watchState(managed_[win]);
    applyWorkspace(managed_[win]);
    if (fullscreen || wantFullscreen) setFullscreen(managed_[win], true);   // the rule state=fullscreen or the program's own _NET_WM_STATE
    if (wantAbove) shell_->setWindowAbove(sub, true);
    emit wmEvent(QJsonObject{{"event", "wm_window_added"}, {"window", describe(managed_[win])}});
    subActivated(shell_->frames()->active());
    QTimer::singleShot(0, this, [this, win] {   // Qt does not necessarily map a foreign window itself
        if (Managed* mm = find(win)) {
            if (wmTraceOn()) wmTrace(QString("WM→X MapWindow %1 (frame visible=%2)").arg(winLabel(win)).arg(mm->sub && mm->sub->isVisible()));
            if (mm->sub && mm->sub->isVisible()) xcb_map_window(conn_, win);
            xcb_flush(conn_);
        }
    });
    if (wmTraceOn()) {
        static const struct { int ms; const char* name; } samples[] = {{100, "+0,1s"}, {400, "+0,4s"}, {1500, "+1,5s"}, {4000, "+4s"}, {8000, "+8s"}, {15000, "+15s"}, {30000, "+30s"}};
        for (const auto& sm : samples) QTimer::singleShot(sm.ms, this, [this, win, name = sm.name] { traceState(win, name); });
    }
    // Some programs (e.g. a GTK terminal) do not paint the window right after mapping and reparenting: a new Expose is requested a few times
    for (int ms : {40, 150, 500}) QTimer::singleShot(ms, this, [this, win] { kickRepaint(win); });
    // Java (NetBeans) does not react to a synthetic Expose if its first paint was lost before the frame was visible: the window stays black until
    // the focus changes. If the window is still completely black, a real Expose is requested from the server (clear_area); a painted window is not touched
    for (int ms : {300, 800, 1600, 3000, 6000}) QTimer::singleShot(ms, this, [this, win] { forceRepaintIfBlack(win); });
    // A transparent splash image (ARGB, e.g. FreeCAD): without a compositor the alpha would show black. Transparent parts are cut away (XShape) by the alpha channel
    if (m.type == "splash" || m.type == "notification") for (int ms : {150, 500, 1200, 2500, 5000}) QTimer::singleShot(ms, this, [this, win] { shapeFromAlpha(win); });
    // The frame's size is computed before the layout is finished (the difference between frame and client area is wrong then): the client area is corrected to the requested size,
    // so the program's window fills the frame and no empty (blue) area is left below it
    for (int ms : {0, 30, 120}) QTimer::singleShot(ms, this, [this, win, size] { fitClient(win, size); });
    // ICCCM: the new window's position and size are told to the program with a synthetic ConfigureNotify (Java dialogs would not learn their size or position otherwise,
    // because the real notice does not come when Qt's container is already the same size)
    for (int ms : {0, 40, 150, 500}) QTimer::singleShot(ms, this, [this, win] { scheduleConfigureNotify(win); });
}

QString WindowManager::atomName(xcb_atom_t atom) {
    if (!atom) return "0";
    auto it = atomNames_.constFind(atom);
    if (it != atomNames_.constEnd()) return *it;
    QString name = QString::number(atom);
    if (xcb_get_atom_name_reply_t* r = xcb_get_atom_name_reply(conn_, xcb_get_atom_name(conn_, atom), nullptr)) {
        name = QString::fromLatin1(xcb_get_atom_name_name(r), xcb_get_atom_name_name_length(r));
        freeReply(r);
    }
    atomNames_.insert(atom, name);
    return name;
}

QString WindowManager::winLabel(xcb_window_t win) {
    QString s = QString("0x%1").arg(win, 0, 16);
    if (Managed* m = find(win)) s += QString(" [%1/%2 \"%3\"]").arg(m->wmInstance, m->wmClass, m->title.left(30));
    return s;
}

void WindowManager::traceEvent(xcb_generic_event_t* ev) {
    const int type = ev->response_type & 0x7f;
    const QString syn = (ev->response_type & 0x80) ? " (synthetic)" : "";
    {   // Events of Qonduit's own Qt windows are left out (they are not part of the conversation between programs and window management)
        xcb_window_t w = 0;
        switch (type) {
        case XCB_CLIENT_MESSAGE: w = reinterpret_cast<xcb_client_message_event_t*>(ev)->window; break;
        case XCB_PROPERTY_NOTIFY: w = reinterpret_cast<xcb_property_notify_event_t*>(ev)->window; break;
        case XCB_CREATE_NOTIFY: w = reinterpret_cast<xcb_create_notify_event_t*>(ev)->window; break;
        case XCB_MAP_NOTIFY: w = reinterpret_cast<xcb_map_notify_event_t*>(ev)->window; break;
        case XCB_REPARENT_NOTIFY: w = reinterpret_cast<xcb_reparent_notify_event_t*>(ev)->window; break;
        default: break;
        }
        if (w && isOwn(w) && !find(w)) return;
    }
    switch (type) {
    case XCB_CREATE_NOTIFY: {
        auto* e = reinterpret_cast<xcb_create_notify_event_t*>(ev);
        wmTrace(QString("X→WM CreateNotify 0x%1 parent=0x%2 %3x%4+%5+%6").arg(e->window, 0, 16).arg(e->parent, 0, 16).arg(e->width).arg(e->height).arg(e->x).arg(e->y));
        break;
    }
    case XCB_MAP_NOTIFY: wmTrace(QString("X→WM MapNotify %1").arg(winLabel(reinterpret_cast<xcb_map_notify_event_t*>(ev)->window))); break;
    case XCB_REPARENT_NOTIFY: {
        auto* e = reinterpret_cast<xcb_reparent_notify_event_t*>(ev);
        wmTrace(QString("X→WM ReparentNotify %1 new parent=0x%2").arg(winLabel(e->window)).arg(e->parent, 0, 16));
        break;
    }
    case XCB_MAP_REQUEST: {
        auto* e = reinterpret_cast<xcb_map_request_event_t*>(ev);
        wmTrace(QString("OHJELMA→WM MapRequest %1 parent=0x%2").arg(winLabel(e->window)).arg(e->parent, 0, 16));
        break;
    }
    case XCB_CONFIGURE_REQUEST: {
        auto* e = reinterpret_cast<xcb_configure_request_event_t*>(ev);
        QStringList f;
        if (e->value_mask & XCB_CONFIG_WINDOW_X) f << QString("x=%1").arg(e->x);
        if (e->value_mask & XCB_CONFIG_WINDOW_Y) f << QString("y=%1").arg(e->y);
        if (e->value_mask & XCB_CONFIG_WINDOW_WIDTH) f << QString("w=%1").arg(e->width);
        if (e->value_mask & XCB_CONFIG_WINDOW_HEIGHT) f << QString("h=%1").arg(e->height);
        if (e->value_mask & XCB_CONFIG_WINDOW_STACK_MODE) f << QString("stack=%1").arg(e->stack_mode);
        wmTrace(QString("PROGRAM→WM ConfigureRequest %1 %2 %3").arg(winLabel(e->window), f.join(' '), find(e->window) ? "(managed: only a synthetic ConfigureNotify back)" : "(unmanaged: done as it is)"));
        break;
    }
    case XCB_CONFIGURE_NOTIFY: {
        auto* e = reinterpret_cast<xcb_configure_notify_event_t*>(ev);
        if (find(e->window) && e->event == e->window)
            wmTrace(QString("X→WM ConfigureNotify %1 %2x%3%4%5 (the program or Qt set the window's size; synthetic ones are ours)")
                        .arg(winLabel(e->window)).arg(e->width).arg(e->height).arg(QString("%1%2%3%4").arg(e->x >= 0 ? "+" : "").arg(e->x).arg(e->y >= 0 ? "+" : "").arg(e->y), syn));
        break;
    }
    case XCB_PROPERTY_NOTIFY: {
        auto* e = reinterpret_cast<xcb_property_notify_event_t*>(ev);
        if ((find(e->window) || docks_.contains(e->window)) && atomName(e->atom) != "_NET_WM_USER_TIME")   // the user time stamp updates on every key press: left out of the log
            wmTrace(QString("OHJELMA→WM PropertyNotify %1 %2 %3").arg(winLabel(e->window), atomName(e->atom), e->state == XCB_PROPERTY_DELETE ? "(poistettu)" : "(muuttui)"));
        break;
    }
    case XCB_CLIENT_MESSAGE: {
        auto* e = reinterpret_cast<xcb_client_message_event_t*>(ev);
        wmTrace(QString("OHJELMA→WM ClientMessage %1 %2 data=[%3 %4 %5 %6]").arg(winLabel(e->window), atomName(e->type)).arg(e->data.data32[0]).arg(e->data.data32[1]).arg(e->data.data32[2]).arg(e->data.data32[3]));
        break;
    }
    case XCB_DESTROY_NOTIFY: wmTrace(QString("X→WM DestroyNotify %1").arg(winLabel(reinterpret_cast<xcb_destroy_notify_event_t*>(ev)->window))); break;
    case XCB_UNMAP_NOTIFY: {
        auto* e = reinterpret_cast<xcb_unmap_notify_event_t*>(ev);
        wmTrace(QString("X→WM UnmapNotify %1%2").arg(winLabel(e->window), syn));
        break;
    }
    case XCB_BUTTON_PRESS: {
        auto* e = reinterpret_cast<xcb_button_press_event_t*>(ev);
        wmTrace(QString("X→WM ButtonPress (grabbed click) %1 button=%2").arg(winLabel(e->event)).arg(e->detail));
        break;
    }
    case XCB_KEY_PRESS: break;
    default:
        if (type != 0) wmTrace(QString("X→WM event type=%1").arg(type));
    }
}

// The window's state at `when`: the X-side geometry and parent, mapping state, the events the program selected, the Qt-side sizes and the color of three points (is the content painted)
void WindowManager::traceState(xcb_window_t win, const char* when) {
    if (!wmTraceOn()) return;
    Managed* m = find(win);
    if (!m) { wmTrace(QString("STATE %1 %2: no longer managed").arg(when, winLabel(win))); return; }
    QString out = QString("TILA %1 %2:").arg(when, winLabel(win));
    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, win), nullptr);
    int gw = 0, gh = 0;
    if (g) { gw = g->width; gh = g->height; out += QString(" X window %1x%2%3%4 depth=%5").arg(g->width).arg(g->height).arg(g->x >= 0 ? "+" : "").arg(QString("%1%2%3").arg(g->x).arg(g->y >= 0 ? "+" : "").arg(g->y)).arg(g->depth); freeReply(g); }
    if (xcb_query_tree_reply_t* t = xcb_query_tree_reply(conn_, xcb_query_tree(conn_, win), nullptr)) {
        out += QString(" parent=0x%1%2").arg(t->parent, 0, 16).arg(t->parent == root_ ? "(root)" : "");
        if (t->parent != root_) {
            if (xcb_get_geometry_reply_t* pg = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, t->parent), nullptr)) { out += QString(" parent size %1x%2").arg(pg->width).arg(pg->height); freeReply(pg); }
        }
        freeReply(t);
    }
    if (xcb_get_window_attributes_reply_t* a = xcb_get_window_attributes_reply(conn_, xcb_get_window_attributes(conn_, win), nullptr)) {
        const char* ms = a->map_state == XCB_MAP_STATE_VIEWABLE ? "viewable" : a->map_state == XCB_MAP_STATE_UNVIEWABLE ? "unviewable(parent hidden)" : "unmapped";
        out += QString(" map_state=%1 all_event_masks=0x%2 (Expose=%3 StructureNotify=%4 PropertyChange=%5 Focus=%6)").arg(ms).arg(a->all_event_masks, 0, 16)
                   .arg(a->all_event_masks & XCB_EVENT_MASK_EXPOSURE ? "yes" : "no").arg(a->all_event_masks & XCB_EVENT_MASK_STRUCTURE_NOTIFY ? "yes" : "no")
                   .arg(a->all_event_masks & XCB_EVENT_MASK_PROPERTY_CHANGE ? "yes" : "no").arg(a->all_event_masks & XCB_EVENT_MASK_FOCUS_CHANGE ? "yes" : "no");
        freeReply(a);
    }
    if (m->container && m->sub) {
        const QPoint gp = m->container->mapToGlobal(QPoint(0, 0));
        out += QString(" | Qt: container %1x%2 position %3,%4 frame %5x%6 visible=%7 active=%8 state=%9")
                   .arg(m->container->width()).arg(m->container->height()).arg(gp.x()).arg(gp.y()).arg(m->sub->width()).arg(m->sub->height())
                   .arg(m->sub->isVisible()).arg(m->sub == shell_->frames()->active()).arg(m->lastState);
        if (QSize(gw, gh) != m->container->size()) out += " | WARNING: the X window's size does not match the Qt container";
    }
    // Painting of the content: the color of three points (background color = not painted)
    if (gw > 20 && gh > 20) {
        const uint32_t bg = Theme::instance().color("panel_bg").rgb() & 0xFFFFFF;
        QStringList px;
        bool allBlank = true;
        for (const QPoint& p : {QPoint(gw / 2, gh / 2), QPoint(8, 8), QPoint(gw - 8, gh - 8)}) {
            xcb_get_image_reply_t* im = xcb_get_image_reply(conn_, xcb_get_image(conn_, XCB_IMAGE_FORMAT_Z_PIXMAP, win, int16_t(p.x()), int16_t(p.y()), 1, 1, 0xffffffff), nullptr);
            if (im && xcb_get_image_data_length(im) >= 3) {
                const uint8_t* d = xcb_get_image_data(im);
                const uint32_t rgb = (uint32_t(d[2]) << 16) | (uint32_t(d[1]) << 8) | d[0];
                px << QString("%1,%2=#%3%4").arg(p.x()).arg(p.y()).arg(rgb, 6, 16, QChar('0')).arg(rgb == bg ? "(background)" : "");
                if (rgb != bg && rgb != 0) allBlank = false;
            } else {
                px << QString("%1,%2=?").arg(p.x()).arg(p.y());
            }
            if (im) freeReply(im);
        }
        out += " | pixels " + px.join(' ');
        if (allBlank && QByteArray(when).startsWith("+") && (QByteArray(when) == "+4s" || QByteArray(when) == "+8s")) dumpBlankJava(win);
    }
    wmTrace(out);
}

// An unpainted Java window: log the process state and the Java threads (AWT-EventQueue = the event thread, AWT-XAWT = X windowing), to see what the program is doing instead of painting
void WindowManager::dumpBlankJava(xcb_window_t win) {
    static QSet<xcb_window_t> dumped;
    if (dumped.contains(win)) return;
    const QByteArray pidData = property(win, a_.netWmPid, kAtomCardinal, 1);
    if (pidData.size() < 4) return;
    const uint32_t pid = *reinterpret_cast<const uint32_t*>(pidData.constData());
    QFile comm(QString("/proc/%1/comm").arg(pid));
    if (!comm.open(QIODevice::ReadOnly) || !QString::fromUtf8(comm.readAll()).startsWith("java")) return;
    dumped.insert(win);
    auto* proc = new QProcess(this);
    const QString label = winLabel(win);
    connect(proc, &QProcess::finished, this, [proc, label, pid] {
        const QString all = QString::fromUtf8(proc->readAllStandardOutput());
        QStringList keep;
        bool inBlock = false;
        int n = 0;
        for (const QString& line : all.split('\n')) {
            if (line.startsWith("\"")) { inBlock = line.contains("AWT-EventQueue") || line.contains("AWT-XAWT") || line.contains("AWT-Shutdown"); n = 0; }
            if (inBlock && n++ < 30) keep << line;
            else if (!line.startsWith("\"") && !inBlock && (line.startsWith("  PID") || (!line.isEmpty() && line[0].isDigit() && !line.contains('"')) || line.trimmed().isEmpty() == false) && keep.isEmpty() && n == 0 && line.contains("pcpu")) keep << line;
        }
        wmTrace(QString("UNPAINTED JAVA WINDOW %1 (pid %2): process and threads\n%3").arg(label).arg(pid).arg((keep.isEmpty() ? all.left(3000) : keep.join('\n'))));
        proc->deleteLater();
    });
    QTimer::singleShot(15000, proc, [proc] { if (proc->state() != QProcess::NotRunning) proc->kill(); });
    proc->start("sh", {"-c", QString("ps -o pid,pcpu,stat,etime,nlwp -p %1; jstack %1 2>&1 || jcmd %1 Thread.print 2>&1").arg(pid)});
}

// A small delay: when the frame is resized, Qt sets the client window's size several times, and stale notices must not shrink the frame back
void WindowManager::scheduleClientSizeCheck(xcb_window_t win) {
    if (!pendingSizeCheck_.insert(win).second) return;
    QTimer::singleShot(90, this, [this, win] {
        pendingSizeCheck_.erase(win);
        Managed* m = find(win);
        if (!m || !m->sub || !m->container || !m->sub->isVisible() || m->sub->isMaximized() || m->sub->isMinimized()) return;
        if (m->sub->property("pk_zoomed").toBool() || m->fullscreen) return;
        const qint64 age = QDateTime::currentMSecsSinceEpoch() - m->managedAtMs;
        if (age < 1000) {   // the layout is still in progress: Qt sets the client window's size several times, and its intermediate state is not followed;
            QTimer::singleShot(int(1000 - age) + 30, this, [this, win] { scheduleClientSizeCheck(win); });   // the program's own size (e.g. a splash image) is checked after that, so it is not missed
            return;
        }
        xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, win), nullptr);
        if (!g) return;
        const QSize client(g->width, g->height);
        freeReply(g);
        if (client == m->container->size() || client.width() < 20 || client.height() < 20) return;
        if (m->sub->property("pk_resizing").toBool()) { scheduleClientSizeCheck(win); return; }   // the user is dragging an edge: wait
        // Window management set the size just now (command, drag, maximize): the program's own adjustment (e.g. to a character grid) does not undo it
        if (QDateTime::currentMSecsSinceEpoch() - m->sub->property("pk_wm_resize").toLongLong() < 1500) return;
        if (wmTraceOn()) wmTrace(QString("WM follows the program's own resize %1: container %2x%3 → program's size %4x%5").arg(winLabel(win)).arg(m->container->width()).arg(m->container->height()).arg(client.width()).arg(client.height()));
        m->sub->resize(m->sub->size() + (client - m->container->size()));   // frame to the client's size
    });
}

// A synthetic ConfigureNotify (root coordinates) for the program: e.g. Java computes its menus' position from it, and the real notice would give the position (0, 0)
void WindowManager::scheduleConfigureNotify(xcb_window_t win) {
    if (!pendingConfigure_.insert(win).second) return;
    QTimer::singleShot(0, this, [this, win] {
        pendingConfigure_.erase(win);
        if (Managed* m = find(win)) {
            publishFrameExtents(*m);
            sendConfigureNotify(*m);
            xcb_flush(conn_);
        }
    });
}

// _NET_FRAME_EXTENTS (left, right, top, bottom): the frame's edges around the client area; Java and GTK compute their window's and menus' position with it
void WindowManager::publishFrameExtents(const Managed& mc) {
    Managed& m = const_cast<Managed&>(mc);
    if (!m.sub || !m.container) return;
    const QPoint off = clientOffset(m);
    const uint32_t ext[4] = {uint32_t(qMax(0, off.x())), uint32_t(qMax(0, m.sub->width() - m.container->width() - off.x())),
                             uint32_t(qMax(0, off.y())), uint32_t(qMax(0, m.sub->height() - m.container->height() - off.y()))};
    if (m.extentsSet && std::equal(ext, ext + 4, m.extents)) return;   // no change: no needless PropertyNotify
    std::copy(ext, ext + 4, m.extents);
    m.extentsSet = true;
    std::copy(ext, ext + 4, lastExtents_);
    if (wmTraceOn()) wmTrace(QString("WM→PROGRAM _NET_FRAME_EXTENTS %1 left=%2 right=%3 top=%4 bottom=%5").arg(winLabel(m.win)).arg(ext[0]).arg(ext[1]).arg(ext[2]).arg(ext[3]));
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, m.win, a_.frameExtents, XCB_ATOM_CARDINAL, 32, 4, ext);
}

void WindowManager::fitClient(xcb_window_t win, const QSize& want) {
    Managed* m = find(win);
    if (!m || !m->sub || !m->container || !m->sub->isVisible() || m->sub->isMaximized() || m->sub->isMinimized()) return;
    if (m->sub->property("pk_zoomed").toBool() || m->fullscreen) return;
    if (QDateTime::currentMSecsSinceEpoch() - m->sub->property("pk_wm_resize").toLongLong() < 1500) return;   // a command, drag or maximize already decided the size
    if (m->container->size() == want) return;
    if (m->hints.clamp(want) != want) return;   // the program's own limits prevent the requested size: leave it
    if (wmTraceOn()) wmTrace(QString("WM fitClient %1: container %2x%3 → target %4x%5").arg(winLabel(win)).arg(m->container->width()).arg(m->container->height()).arg(want.width()).arg(want.height()));
    m->sub->resize(m->sub->size() + (want - m->container->size()));
}

// Asks the program to paint its window: sends a synthetic Expose event for the whole window (no effect unless the window is visible)
void WindowManager::kickRepaint(xcb_window_t win) {
    Managed* m = find(win);
    if (!m || !m->sub || !m->sub->isVisible() || m->sub->isMinimized()) return;
    // A synthetic Expose (not clear_area: it would clear content already painted with the background color)
    xcb_expose_event_t ev{};
    ev.response_type = XCB_EXPOSE;
    ev.window = win;
    ev.width = uint16_t(m->container ? m->container->width() : 0);
    ev.height = uint16_t(m->container ? m->container->height() : 0);
    if (ev.width == 0 || ev.height == 0) return;
    if (wmTraceOn()) wmTrace(QString("WM→PROGRAM synthetic Expose %1 %2x%3").arg(winLabel(win)).arg(ev.width).arg(ev.height));
    xcb_send_event(conn_, 0, win, XCB_EVENT_MASK_EXPOSURE, reinterpret_cast<const char*>(&ev));
    xcb_flush(conn_);
}

// The frame's shape (XShape, ShapeRectangles) is made from the alpha channel of an ARGB window (depth 32): the desktop shows through the transparent parts.
// There is no compositor, so the edges are hard (alpha >= 128 = visible), but an irregular splash image looks right
void WindowManager::shapeFromAlpha(xcb_window_t win) {
    Managed* m = find(win);
    if (!m || !m->container || !m->sub || !m->sub->isVisible()) return;
    static int shapeOpcode = -1;
    if (shapeOpcode < 0) {
        xcb_query_extension_reply_t* r = xcb_query_extension_reply(conn_, xcb_query_extension(conn_, 5, "SHAPE"), nullptr);
        shapeOpcode = r && r->present ? r->major_opcode : 0;
        freeReply(r);
    }
    if (shapeOpcode == 0) return;
    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, win), nullptr);
    if (!g) return;
    const int w = g->width, h = g->height, depth = g->depth;
    freeReply(g);
    if (depth != 32 || w < 2 || h < 2 || qint64(w) * h > 16000000) return;
    xcb_get_image_reply_t* im = xcb_get_image_reply(conn_, xcb_get_image(conn_, XCB_IMAGE_FORMAT_Z_PIXMAP, win, 0, 0, uint16_t(w), uint16_t(h), 0xffffffff), nullptr);
    if (!im) return;
    const uint8_t* d = xcb_get_image_data(im);
    const int len = xcb_get_image_data_length(im);
    if (len < w * h * 4) { free(im); return; }
    struct Rect { int16_t x, y; uint16_t w, h; };
    QList<Rect> rects;
    QList<Rect> prevRow;   // the previous row's runs: identical consecutive rows are merged into one band (YXBanded)
    int opaque = 0, bandStart = 0;
    auto runs = [&](int y) {
        QList<Rect> out;
        int x = 0;
        while (x < w) {
            while (x < w && d[(y * w + x) * 4 + 3] < 128) ++x;
            const int x0 = x;
            while (x < w && d[(y * w + x) * 4 + 3] >= 128) ++x;
            if (x > x0) out.append(Rect{int16_t(x0), int16_t(y), uint16_t(x - x0), 1});
            opaque += x - x0;
        }
        return out;
    };
    auto flush = [&](int endY) {
        for (Rect r : prevRow) { r.y = int16_t(bandStart); r.h = uint16_t(endY - bandStart); rects.append(r); }
    };
    for (int y = 0; y < h; ++y) {
        QList<Rect> row = runs(y);
        bool same = row.size() == prevRow.size();
        for (int i = 0; same && i < row.size(); ++i) same = row[i].x == prevRow[i].x && row[i].w == prevRow[i].w;
        if (!same) { flush(y); prevRow = row; bandStart = y; }
    }
    flush(h);
    free(im);
    if (opaque == 0 || opaque == w * h) return;   // not painted yet or fully opaque: no shape
    // ShapeRectangles: [major, minor=1, length(2)] [operation, kind, ordering, pad] [window(4)] [x(2), y(2)] [rectangles]; xcb fills in the length itself
    char head[16] = {};
    head[1] = 1;
    head[4] = 0;   // Set
    head[5] = 0;   // Bounding
    head[6] = 2;   // YXBanded
    const uint32_t cw = uint32_t(m->sub->winId());   // the top-level frame: its shape shows the desktop through the transparent parts
    std::memcpy(head + 8, &cw, 4);
    iovec iov[3];
    iov[0].iov_base = head;
    iov[0].iov_len = 4;
    iov[1].iov_base = head + 4;
    iov[1].iov_len = 12;
    iov[2].iov_base = const_cast<Rect*>(rects.constData());
    iov[2].iov_len = size_t(rects.size()) * sizeof(Rect);
    xcb_protocol_request_t req{};
    req.count = 3;
    req.opcode = uint8_t(shapeOpcode);
    req.isvoid = 1;
    xcb_send_request(conn_, 0, iov, &req);
    xcb_flush(conn_);
    m->container->setProperty("pk_shaped", true);
}

void WindowManager::forceRepaintIfBlack(xcb_window_t win) {
    Managed* m = find(win);
    if (m && (m->type == "splash" || m->type == "notification")) return;   // the transparent parts of an ARGB splash image are black
    if (!m || !m->sub || !m->sub->isVisible() || m->sub->isMinimized() || !m->container) return;
    const int w = m->container->width(), h = m->container->height();
    if (w < 40 || h < 40) return;
    int sampled = 0;
    for (const QPoint& p : {QPoint(w / 2, h / 2), QPoint(8, 8), QPoint(w - 8, h - 8)}) {
        xcb_get_image_reply_t* im = xcb_get_image_reply(conn_, xcb_get_image(conn_, XCB_IMAGE_FORMAT_Z_PIXMAP, win, int16_t(p.x()), int16_t(p.y()), 1, 1, 0xffffffff), nullptr);
        if (!im || xcb_get_image_data_length(im) < 3) { free(im); continue; }   // a point outside the screen (window larger than the display)
        const uint8_t* d = xcb_get_image_data(im);
        const bool black = d[0] == 0 && d[1] == 0 && d[2] == 0;
        free(im);
        if (!black) return;
        ++sampled;
    }
    if (sampled < 2) return;
    if (wmTraceOn()) wmTrace(QString("WM window %1 is still black: requesting a real Expose (clear_area)").arg(winLabel(win)));
    xcb_clear_area(conn_, 1, win, 0, 0, 0, 0);
    xcb_flush(conn_);
}

void WindowManager::unmanage(xcb_window_t win, bool alive) {
    Managed* m = find(win);
    if (!m) return;
    if (wmTraceOn()) wmTrace(QString("WM unmanage %1 (program alive=%2)").arg(winLabel(win)).arg(alive));
    Managed copy = *m;
    managed_.remove(win);
    order_.removeAll(win);
    for (auto it = wsLastActive_.begin(); it != wsLastActive_.end();) it = it.value() == win ? wsLastActive_.erase(it) : std::next(it);
    if (alive) {   // a hidden window is returned to the root before the frame is destroyed
        xcb_unmap_window(conn_, win);
        xcb_reparent_window(conn_, win, root_, 0, 0);
        const uint32_t withdrawn[2] = {0 /* WithdrawnState */, 0};
        xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, win, a_.wmState, a_.wmState, 32, 2, withdrawn);
    }
    publishClientList();
    xcb_flush(conn_);
    QTimer::singleShot(0, this, [this] { updateFullscreenMode(); });   // a full-screen window went away: the taskbar comes back
    emit wmEvent(QJsonObject{{"event", "wm_window_removed"}, {"xid", qint64(win)}});
    if (copy.sub) {
        copy.sub->removeEventFilter(this);
        copy.sub->close();   // WA_DeleteOnClose
    }
}

void WindowManager::requestClose(xcb_window_t win) {
    Managed* m = find(win);
    if (!m) return;
    if (m->deleteSupported) {   // a polite close request: the program can ask about saving
        xcb_client_message_event_t ev{};
        ev.response_type = XCB_CLIENT_MESSAGE;
        ev.format = 32;
        ev.window = win;
        ev.type = a_.protocols;
        ev.data.data32[0] = a_.deleteWindow;
        ev.data.data32[1] = XCB_CURRENT_TIME;
        xcb_send_event(conn_, 0, win, XCB_EVENT_MASK_NO_EVENT, reinterpret_cast<const char*>(&ev));
    } else {
        xcb_kill_client(conn_, win);
    }
    xcb_flush(conn_);
}

bool WindowManager::eventFilter(QObject* watched, QEvent* event) {
    if (event->type() == QEvent::Resize && watched == shell_->desktop()->viewport()) {
        emit wmEvent(areaEvent());
        return QObject::eventFilter(watched, event);
    }
    if ((event->type() == QEvent::Move || event->type() == QEvent::Resize) && !managed_.isEmpty()) {
        if (Managed* m = findBySub(qobject_cast<FrameWindow*>(watched))) {
            if (wmTraceOn()) wmTrace(QString("Qt frame %1 %2: frame %3x%4 container %5x%6").arg(winLabel(m->win), event->type() == QEvent::Move ? "moved" : "resized").arg(m->sub->width()).arg(m->sub->height())
                                         .arg(m->container ? m->container->width() : 0).arg(m->container ? m->container->height() : 0));
            scheduleConfigureNotify(m->win);   // ICCCM: when the window moves, the program is told the new position
        }
    }
    if (event->type() == QEvent::Close && !releasing_) {
        if (Managed* m = findBySub(qobject_cast<FrameWindow*>(watched))) {   // closing is a request to the program
            event->ignore();
            requestClose(m->win);
            return true;
        }
    }
    return QObject::eventFilter(watched, event);
}

void WindowManager::activate(xcb_window_t win) {
    Managed* m = find(win);
    if (!m || !m->sub) return;
    if (wmTraceOn()) wmTrace(QString("WM activate %1").arg(winLabel(win)));
    if (!m->sub->isVisible()) {
        m->sub->showNormal();
        m->sub->show();
    }
    shell_->frames()->activate(m->sub);   // raises to the front
}

void WindowManager::subActivated(FrameWindow* sub) {
    Managed* active = findBySub(sub);
    if (active && active->sub && active->sub->property("pk_urgent").toBool()) {   // activating acknowledges the attention request
        active->sub->setProperty("pk_urgent", false);
        shell_->refreshTaskbar();
    }
    for (Managed& m : managed_) grabButtons(m, &m != active);   // click to focus: only the inactive ones are grabbed
    if (active) {
        const xcb_window_t win = active->win;
        QTimer::singleShot(0, this, [this, win] { setFocus(win); kickRepaint(win); });
    } else if (!sub) {   // no active window: the keyboard back to the shell (the registry gives Qonduit's own window the focus itself)
        if (QWindow* w = shell_->windowHandle()) w->requestActivate();
    }
    updateFullscreenMode();
    const xcb_window_t activeWin = active ? active->win : XCB_NONE;
    if (activeWin != lastActive_) {
        lastActive_ = activeWin;
        emit wmEvent(QJsonObject{{"event", "wm_window_activated"}, {"xid", qint64(activeWin)}});
    }
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, root_, a_.activeWindow, kAtomWindow, 32, 1, &activeWin);
    xcb_flush(conn_);
}

void WindowManager::setFocus(xcb_window_t win) {
    Managed* m = find(win);
    if (!m) return;
    if (wmTraceOn()) wmTrace(QString("WM→X SetInputFocus %1 (WM_TAKE_FOCUS supported=%2)").arg(winLabel(win)).arg(m->takeFocus));
    xcb_set_input_focus(conn_, XCB_INPUT_FOCUS_POINTER_ROOT, win, XCB_CURRENT_TIME);
    if (m->takeFocus) {
        xcb_client_message_event_t ev{};
        ev.response_type = XCB_CLIENT_MESSAGE;
        ev.format = 32;
        ev.window = win;
        ev.type = a_.protocols;
        ev.data.data32[0] = a_.takeFocus;
        ev.data.data32[1] = XCB_CURRENT_TIME;
        xcb_send_event(conn_, 0, win, XCB_EVENT_MASK_NO_EVENT, reinterpret_cast<const char*>(&ev));
    }
    xcb_flush(conn_);
}

void WindowManager::grabButtons(Managed& m, bool grab) {
    if (m.grabbed == grab) return;
    m.grabbed = grab;
    if (grab) {
        xcb_grab_button(conn_, 0, m.win, XCB_EVENT_MASK_BUTTON_PRESS, XCB_GRAB_MODE_SYNC, XCB_GRAB_MODE_ASYNC, XCB_NONE, XCB_NONE,
                        XCB_BUTTON_INDEX_ANY, XCB_MOD_MASK_ANY);
    } else {
        xcb_ungrab_button(conn_, XCB_BUTTON_INDEX_ANY, m.win, XCB_MOD_MASK_ANY);
    }
}

void WindowManager::onButtonPress(xcb_window_t win, xcb_timestamp_t time) {
    activate(win);
    xcb_allow_events(conn_, XCB_ALLOW_REPLAY_POINTER, time);   // the click still goes to the program
}

void WindowManager::onProperty(xcb_window_t win, xcb_atom_t prop) {
    if (docks_.contains(win) && (prop == a_.strutPartial || prop == a_.strut)) { updateStruts(); return; }
    Managed* m = find(win);
    if (!m) return;
    if (prop == XCB_ATOM_WM_NAME || prop == a_.netWmName) {
        m->title = readTitle(win);
        if (m->sub) m->sub->setWindowTitle(m->title.isEmpty() ? m->wmClass : m->title);
        emit wmEvent(QJsonObject{{"event", "wm_window_changed"}, {"xid", qint64(win)}, {"title", m->title}});
    } else if (prop == XCB_ATOM_WM_NORMAL_HINTS) {
        SizeHints nh;   // only the program's own change (with the limits): Qt's own rewrites do not contain them
        if (readHints(win, &nh)) {
            m->hints = nh;
            applyHints(*m);
        }
    } else if (prop == XCB_ATOM_WM_HINTS) {   // XUrgencyHint (bit 8): the program asks for attention
        const QByteArray b = property(win, XCB_ATOM_WM_HINTS, XCB_ATOM_WM_HINTS, 2);
        if (b.size() >= 4) setUrgent(*m, reinterpret_cast<const uint32_t*>(b.constData())[0] & 256u);
    }
}

void WindowManager::onClientMessage(xcb_client_message_event_t* ev) {
    if (ev->type == a_.requestFrameExtents) {   // EWMH: the program asks for the frame's edges BEFORE mapping (Java waits for the answer before deciding its window's size and insets)
        const Managed* m = find(ev->window);
        const uint32_t* ext = m && m->extentsSet ? m->extents : lastExtents_;
        if (wmTraceOn()) wmTrace(QString("WM→PROGRAM answer _NET_REQUEST_FRAME_EXTENTS 0x%1: left=%2 right=%3 top=%4 bottom=%5").arg(ev->window, 0, 16).arg(ext[0]).arg(ext[1]).arg(ext[2]).arg(ext[3]));
        xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, ev->window, a_.frameExtents, XCB_ATOM_CARDINAL, 32, 4, ext);
        xcb_flush(conn_);
        return;
    }
    if (trayMgr_ && ev->window == trayMgr_ && ev->type == a_.trayOpcode) {   // _NET_SYSTEM_TRAY_OPCODE
        if (ev->data.data32[1] == 0 /* REQUEST_DOCK */) {
            const xcb_window_t icon = ev->data.data32[2];
            if (icon && !trayIcons_.contains(icon) && !find(icon)) {
                const uint32_t mask = XCB_EVENT_MASK_STRUCTURE_NOTIFY | XCB_EVENT_MASK_PROPERTY_CHANGE;
                xcb_change_window_attributes(conn_, icon, XCB_CW_EVENT_MASK, &mask);
                trayIcons_.append(icon);
                if (compositeOk_) {   // a 32-bit window: the alpha is drawn in the host
                    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, icon), nullptr);
                    if (g && g->depth == 32) argbIcons_.insert(icon);
                    freeReply(g);
                }
                emit trayIconDocked(icon);
            }
        }
        return;
    }
    if (ev->type == a_.netWmState) {   // _NET_WM_STATE: action 0 = remove, 1 = add, 2 = toggle; two states at a time
        if (Managed* m = find(ev->window)) {
            const uint32_t action = ev->data.data32[0];
            for (int i = 1; i <= 2; ++i) {
                const xcb_atom_t st = ev->data.data32[i];
                if (!st) continue;
                const bool cur = st == a_.stateDemands ? m->sub && m->sub->property("pk_urgent").toBool() : st == a_.stateFullscreen ? m->fullscreen
                                 : st == a_.stateAbove ? m->sub && m->sub->property("pk_above").toBool() : m->sub && isZoomed(m->sub);
                const bool want = action == 2 ? !cur : action == 1;
                if (st == a_.stateDemands) setUrgent(*m, want);
                else if (st == a_.stateAbove) { if (m->sub) shell_->setWindowAbove(m->sub, want); }
                else if (st == a_.stateFullscreen) {
                    setFullscreen(*m, action == 2 ? !m->fullscreen : action == 1);
                } else if (st == a_.stateMaxVert || st == a_.stateMaxHorz) {
                    QString err;
                    setState(ev->window, want ? "maximized" : "normal", &err);   // full screen is handled as maximizing (the window fills the desktop area)
                }
            }
        }
        return;
    }
    if (ev->type == a_.activeWindow) {
        if (find(ev->window)) {
            activate(ev->window);
        } else if (isOwn(ev->window)) {   // activating an own window (Qt's requestActivate)
            xcb_set_input_focus(conn_, XCB_INPUT_FOCUS_POINTER_ROOT, ev->window, XCB_CURRENT_TIME);
        }
    } else if (ev->type == a_.currentDesktop) {
        switchWorkspace(int(ev->data.data32[0]));
    } else if (ev->type == a_.netWmDesktop) {
        QString err;
        const uint32_t d = ev->data.data32[0];
        moveToWorkspace(ev->window, d == 0xFFFFFFFFu ? -1 : int(d), &err);
    } else if (ev->type == a_.closeWindow) {
        requestClose(ev->window);
    } else if (ev->type == a_.wmChangeState && ev->data.data32[0] == 3 /* IconicState */) {
        if (Managed* m = find(ev->window)) if (m->sub) m->sub->showMinimized();
    }
}

void WindowManager::onConfigureRequest(xcb_configure_request_event_t* ev) {
    if (Managed* m = find(ev->window)) {
        sendConfigureNotify(*m);   // the frame decides the size and position; tell the program the geometry in effect
        return;
    }
    // Unmanaged and own windows get what they ask for
    uint32_t values[7];
    int n = 0;
    if (ev->value_mask & XCB_CONFIG_WINDOW_X) values[n++] = uint32_t(int32_t(ev->x));
    if (ev->value_mask & XCB_CONFIG_WINDOW_Y) values[n++] = uint32_t(int32_t(ev->y));
    if (ev->value_mask & XCB_CONFIG_WINDOW_WIDTH) values[n++] = ev->width;
    if (ev->value_mask & XCB_CONFIG_WINDOW_HEIGHT) values[n++] = ev->height;
    if (ev->value_mask & XCB_CONFIG_WINDOW_BORDER_WIDTH) values[n++] = ev->border_width;
    if (ev->value_mask & XCB_CONFIG_WINDOW_SIBLING) values[n++] = ev->sibling;
    if (ev->value_mask & XCB_CONFIG_WINDOW_STACK_MODE) values[n++] = ev->stack_mode;
    xcb_configure_window(conn_, ev->window, ev->value_mask, values);
}

void WindowManager::sendConfigureNotify(const Managed& m) {
    if (!m.container) return;
    const QPoint p = m.container->mapToGlobal(QPoint(0, 0));
    xcb_configure_notify_event_t ce{};
    ce.response_type = XCB_CONFIGURE_NOTIFY;
    ce.event = m.win;
    ce.window = m.win;
    ce.x = int16_t(p.x());
    ce.y = int16_t(p.y());
    ce.width = uint16_t(m.container->width());
    ce.height = uint16_t(m.container->height());
    if (wmTraceOn()) wmTrace(QString("WM→PROGRAM synthetic ConfigureNotify %1 %2x%3 in root coordinates %4,%5").arg(winLabel(m.win)).arg(ce.width).arg(ce.height).arg(ce.x).arg(ce.y));
    xcb_send_event(conn_, 0, m.win, XCB_EVENT_MASK_STRUCTURE_NOTIFY, reinterpret_cast<const char*>(&ce));
}
