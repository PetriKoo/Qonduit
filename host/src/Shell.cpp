#include "ShellInternal.h"

// --- Shell -------------------------------------------------------------------------------------

Shell::Shell(const QString& socketPath, const QString& specDir, const QString& cacheDir, bool showSplash, QWidget* parent) : QWidget(parent), specDir_(specDir) {
    setWindowTitle("Qonduit");
    Theme::instance().setAssetDirs({specDir + "/wallpapers", cacheDir + "/wallpapers"});
    baseFont_ = QApplication::font();
    connect(&Theme::instance(), &Theme::changed, this, &Shell::applyFont);
    Theme::instance().setImageDirs({specDir, specDir + "/images", cacheDir + "/images"});
    connect(&Theme::instance(), &Theme::changed, this, &Shell::applyAppStyle);
    qApp->installEventFilter(this);   // a click on the desktop or the taskbar removes the window's activity (the shell gets the focus)
    applyAppStyle();
    mark_ = QPixmap(specDir + "/logo-mark.png");
    icon_ = QIcon(mark_);
    desktop_ = new Desktop(this);
    frames_ = new FrameRegistry(desktop_, this);
    objects_ = new ObjectDesktop(this, specDir, cacheDir, this);
    desktop_->setBackdrop(objects_->rootPane());
    // The taskbar is a top-level window of its own (like the window frames), so the frames do not cover it
    taskWin_ = new QWidget(nullptr, Qt::Window | Qt::FramelessWindowHint | Qt::X11BypassWindowManagerHint | Qt::WindowDoesNotAcceptFocus);
    taskWin_->setAttribute(Qt::WA_ShowWithoutActivating);
    taskWin_->setAttribute(Qt::WA_QuitOnClose, false);
    taskWin_->setWindowTitle("qonduit-taskbar");
    auto* taskLay = new QVBoxLayout(taskWin_);
    taskLay->setContentsMargins(0, 0, 0, 0);
    taskLay->setSpacing(0);
    taskBar_ = new TaskBar(desktop_, frames_, socketPath, QPixmap(specDir + "/logo-mark.png"), specDir, taskWin_);
    taskLay->addWidget(taskBar_);
    taskSpacer_ = new QWidget(this);
    taskBar_->installEventFilter(this);   // a change of visibility and size -> the taskbar's position
    connect(frames_, &FrameRegistry::raised, this, &Shell::raiseTaskbar);
    connect(taskBar_, &TaskBar::shutdownRequested, this, &Shell::requestShutdown, Qt::QueuedConnection);   // the menu closes before the confirmation
    connect(taskBar_, &TaskBar::workspaceRequested, this, &Shell::workspaceRequested);
    connect(&ShellQml::instance(), &ShellQml::changed, this, [this](const QString& target) {   // the window frame's QML changed: the open windows are updated too
        if (target != "windowframe") return;
        const QString src = ShellQml::instance().source("windowframe");
        if (src.isEmpty()) return;   // without a source the open ones keep their frames
        for (FrameWindow* sub : frames_->frames()) {
            if (auto* f = qobject_cast<WindowFrame*>(sub->widget())) f->reload(src, ShellQml::instance().data("windowframe"));
        }
    });
    connect(taskBar_, &TaskBar::taskMenuRequested, this, &Shell::onTaskMenuRequested);
    connect(frames_, &FrameRegistry::menuRequested, this, &Shell::onTaskMenuRequested);   // a right click on the title bar: the same menu as on the taskbar button
    connect(taskBar_, &TaskBar::qmlEventForwarded, this, [this](const QString& name, const QJsonValue& value) {
        if (QObject* owner = ShellQml::instance().owner("taskbar"))
            if (auto* client = qobject_cast<ClientConnection*>(owner))
                client->send({{"event", "shell_qml_event"}, {"target", "taskbar"}, {"name", name}, {"value", value}});
    });
    connect(taskBar_, &TaskBar::startMenuTriggered, this, [this](QObject* owner, const QString& id) {
        if (auto* client = qobject_cast<ClientConnection*>(owner)) client->send({{"event", "menu_action"}, {"menu", "start"}, {"id", id}});
    });

    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(0, 0, 0, 0);
    lay->setSpacing(0);
    lay->addWidget(desktop_, 1);
    lay->addWidget(taskSpacer_);
    syncTaskbar();
    connect(desktop_, &Desktop::areaResized, this, &Shell::relayoutMonitors);
    connect(qApp, &QGuiApplication::screenAdded, this, [this](QScreen* sc) {
        connect(sc, &QScreen::geometryChanged, this, &Shell::applyMonitors);
        applyMonitors();
    });
    connect(qApp, &QGuiApplication::screenRemoved, this, &Shell::applyMonitors);
    connect(qApp, &QGuiApplication::primaryScreenChanged, this, &Shell::applyMonitors);
    for (QScreen* sc : QGuiApplication::screens()) connect(sc, &QScreen::geometryChanged, this, &Shell::applyMonitors);

    const QPixmap logo(specDir + "/logo.png");
    if (showSplash && !logo.isNull()) {
        const Theme& th = Theme::instance();
        splash_ = new Splash(logo, th.timing("splash_fade_in"), th.timing("splash_hold"), th.timing("splash_fade_out"), this);
        connect(splash_, &Splash::finished, this, [this] {
            desktop_->setFocus();
            QTimer::singleShot(0, this, &Shell::layoutScreens);   // the splash screen's cover away (several displays)
        });
    }
}

FrameWindow* Shell::addWindow(QWidget* content, const QString& title, const QSize& size, bool decorated, bool taskbar, bool foreign, bool activate, bool show) {
    content->setPalette(QApplication::palette());   // the frame's colors must not leak into the content
    // The module's QML frame (windowframe): title bar and border; before the module has sent it, the spec folder's default is used
    QString frameQml = ShellQml::instance().source("windowframe");
    QVariantMap frameData = ShellQml::instance().data("windowframe");
    if (frameQml.isEmpty()) {
        QFile f(specDir_ + "/qml/windowframe.qml");
        if (f.open(QIODevice::ReadOnly)) frameQml = QString::fromUtf8(f.readAll());
    }
    WindowFrame* frame = decorated && !frameQml.isEmpty() ? WindowFrame::create(frames_, content, frameQml, frameData) : nullptr;
    auto* sub = new FrameWindow(frames_);
    if (foreign) sub->setProperty("pk_foreign", true);   // an X client's window: window management gives the keyboard focus
    sub->setContent(frame ? static_cast<QWidget*>(frame) : content);
    if (frame) {
        sub->setProperty("pk_framed", true);
        frame->attach(sub);
    }
    if (!taskbar) sub->setProperty("pk_skip_taskbar", true);
    if (!decorated) {   // a frameless window (e.g. a transparent splash image): no background, so the desktop shows through the program's shape (XShape)
        sub->setAttribute(Qt::WA_NoSystemBackground);
        sub->setAutoFillBackground(false);
        content->setAttribute(Qt::WA_NoSystemBackground);
        content->setAutoFillBackground(false);
    }
    sub->setWindowTitle(title);
    sub->setWindowIcon(icon_);
    sub->resize(size);
    const int n = int(frames_->frames().size()) - 1;
    const QPoint base = multi_ ? desktop_->viewport()->mapFromGlobal(primaryWorkRect().topLeft()) : QPoint(0, 0);   // with several displays on the primary display
    sub->move(base + QPoint(80 + 30 * (n % 8), 60 + 30 * (n % 8)));

    connect(sub, &FrameWindow::windowStateChanged, this, [this](Qt::WindowStates, Qt::WindowStates) { taskBar_->scheduleRebuild(); });
    connect(sub, &QWidget::windowTitleChanged, taskBar_, [this](const QString&) { taskBar_->scheduleRebuild(); });
    connect(sub, &QObject::destroyed, taskBar_, [this] { taskBar_->scheduleRebuild(); });

    if (show) sub->show();
    if (show && activate) frames_->activate(sub);
    taskBar_->scheduleRebuild();
    return sub;
}

void Shell::notify(const QString& text) { taskBar_->notify(text); }

void Shell::start() {
    if (!splash_) return;
    splash_->show();
    layoutScreens();
    splash_->start();
}

// The shutdown confirmation as QML (sent by the module, protocol 13.6): colors from the theme, texts from the string pack. Modal, the focus at first on the safe choice (No).
class ShutdownDialog : public QDialog {
public:
    ShutdownDialog(const QString& qmlSource, const QVariantMap& extra, QWidget* parent) : QDialog(parent, Qt::Dialog | Qt::FramelessWindowHint) {
        setModal(true);
        setObjectName("shutdownDialog");
        QVariantMap colors;
        for (const char* key : {"panel_bg", "panel_text", "accent", "accent_hover"}) colors.insert(key, Theme::instance().color(key).name(QColor::HexArgb));
        QVariantMap data = extra;
        data.insert("colors", colors);
        data.insert("title", uiText("shutdown.title"));
        data.insert("question", uiText("shutdown.question"));
        data.insert("yes", uiText("button.yes"));
        data.insert("no", uiText("button.no"));
        view_ = new QmlView(nullptr, "shutdown", data);
        ShellQml::instance().watch(view_, "shutdown");
        QString err;
        ok_ = !qmlSource.isEmpty() && view_->load(qmlSource, &err);
        if (!qmlSource.isEmpty() && !ok_) ShellQml::instance().reportError("shutdown", err);
        auto* lay = new QVBoxLayout(this);
        lay->setContentsMargins(0, 0, 0, 0);
        lay->addWidget(view_);
        setFixedSize(440, 190);
        connect(view_, &QmlView::qmlEvent, this, [this](const QString& name, const QJsonValue& value) {
            if (name != "answer") return;
            confirmed_ = value.toObject().value("button").toString() == "yes";
            done(confirmed_ ? Accepted : Rejected);
        });
    }
    bool ok() const { return ok_; }
    bool confirmed() const { return confirmed_; }
    QmlView* view() const { return view_; }

protected:
    void showEvent(QShowEvent* e) override {
        QDialog::showEvent(e);
        if (QWidget* p = parentWidget()) move(Shell::dialogCenter(p) - rect().center());   // in the middle of the primary display's work area
        view_->setFocus();
        focusSafe();
        QTimer::singleShot(0, this, [this] { focusSafe(); });   // the window becoming visible can reset the focus: make sure of the safe choice
    }

private:
    void focusSafe() {
        if (QObject* no = view_->findObject("btn:no")) QMetaObject::invokeMethod(no, "forceActiveFocus");
    }

    QmlView* view_ = nullptr;
    bool ok_ = false;
    bool confirmed_ = false;
};

QJsonObject Shell::debugShutdown(const QString& action) {
    auto* dlg = static_cast<ShutdownDialog*>(shutdownDialog_.data());   // the pointer always refers to a ShutdownDialog
    if (!dlg) return {{"event", "debug_shutdown_dialog"}, {"open", false}};
    QmlView* v = dlg->view();
    QJsonObject out{{"event", "debug_shutdown_dialog"}, {"open", true}};
    for (const char* name : {"title", "question"}) {
        if (QObject* o = v->findObject(name)) out.insert(name, o->property("text").toString());
    }
    QJsonArray buttons;
    for (const char* name : {"btn:yes", "btn:no"}) if (QObject* o = v->findObject(name)) buttons.append(o->property("text").toString());
    out.insert("buttons", buttons);
    if (QObject* no = v->findObject("btn:no")) out.insert("default_focus", no->property("focus").toBool() || no->property("activeFocus").toBool());
    if (action == "yes" || action == "no") {
        if (QObject* b = v->findObject("btn:" + action)) QMetaObject::invokeMethod(b, "click");
    } else if (action == "escape" || action == "enter") {
        const int key = action == "escape" ? Qt::Key_Escape : Qt::Key_Return;
        QKeyEvent down(QEvent::KeyPress, key, Qt::NoModifier);
        QApplication::sendEvent(v, &down);
        QKeyEvent up(QEvent::KeyRelease, key, Qt::NoModifier);
        QApplication::sendEvent(v, &up);
    }
    return out;
}

void Shell::requestShutdown() {
    if (shutdownDialog_) {   // the confirmation is already open
        shutdownDialog_->raise();
        return;
    }
    {
        ShutdownDialog dlg(ShellQml::instance().source("shutdown"), ShellQml::instance().data("shutdown"), this);
        if (dlg.ok()) {
            shutdownDialog_ = &dlg;
            dlg.exec();
            shutdownDialog_ = nullptr;
            if (dlg.confirmed()) emit shutdownConfirmed();
            return;
        }
    }
    // Fallback: if the module has not sent the QML or it does not load, Qt's ordinary dialog is used
    QMessageBox box(QMessageBox::Question, uiText("shutdown.title"), uiText("shutdown.question"), QMessageBox::NoButton, this);
    QPushButton* yes = box.addButton(uiText("button.yes"), QMessageBox::YesRole);
    box.addButton(uiText("button.no"), QMessageBox::NoRole);
    box.exec();
    if (box.clickedButton() == yes) emit shutdownConfirmed();
}

void Shell::shutdownNow() { emit shutdownConfirmed(); }

// The taskbar's window: with one display at the reserved space, with several at the primary display's bottom edge; hidden when the bar is hidden
void Shell::syncTaskbar() {
    if (!taskWin_ || !taskBar_) return;
    const bool show = taskBar_->isVisibleTo(taskWin_);
    const int h = taskBar_->height();
    taskSpacer_->setFixedHeight(multi_ || !show ? 0 : h);
    if (!show) { taskWin_->hide(); return; }
    QRect g;
    if (multi_) {
        for (const MonitorInfo& m : hostMonitorInfos()) if (m.primary) g = QRect(m.rect.x(), m.rect.bottom() + 1 - h, m.rect.width(), h);
    } else {
        g = QRect(mapToGlobal(QPoint(0, height() - h)), QSize(width(), h));
        if (!isVisible()) g = QRect();
    }
    if (g.isEmpty()) return;
    taskWin_->setGeometry(g);
    taskWin_->show();
    raiseTaskbar();
}

void Shell::raiseTaskbar() {
    if (taskWin_ && taskWin_->isVisible()) taskWin_->raise();
}

bool Shell::eventFilter(QObject* watched, QEvent* event) {
    if (watched == taskBar_ && (event->type() == QEvent::Show || event->type() == QEvent::Hide || event->type() == QEvent::Resize)) QTimer::singleShot(0, this, &Shell::syncTaskbar);
    if (event->type() == QEvent::MouseButtonPress && frames_ && frames_->active()) {
        auto* w = qobject_cast<QWidget*>(watched);
        if (w && w->window() == this) frames_->activate(nullptr);
    }
    return QWidget::eventFilter(watched, event);
}

void Shell::showEvent(QShowEvent* event) {
    QWidget::showEvent(event);
    QTimer::singleShot(0, this, &Shell::syncTaskbar);
}

void Shell::moveEvent(QMoveEvent* event) {
    QWidget::moveEvent(event);
    syncTaskbar();
}

void Shell::closeEvent(QCloseEvent* event) {
    if (quitting_) {   // shutdown has already been confirmed (or came as a signal)
        event->accept();
        return;
    }
    event->ignore();   // in full screen closing (Alt+F4) first asks for confirmation
    requestShutdown();
}

// --- Desktops on several displays ---------------------------------------------------------------------

void Shell::applyMonitors() {
    const QList<MonitorInfo> mons = hostMonitorInfos();
    const bool multi = mons.size() > 1;
    auto* lay = static_cast<QVBoxLayout*>(layout());
    if (multi != multi_) {
        multi_ = multi;
        if (multi) { lay->removeWidget(taskSpacer_); taskSpacer_->hide(); }   // the taskbar is placed by hand at the primary display's bottom edge
        else { lay->addWidget(taskSpacer_); taskSpacer_->show(); }
    }
    if (spanMonitors_ && multi && !isFullScreen()) {   // the shell covers the union of all displays
        QRect all;
        for (const MonitorInfo& m : mons) all = all.united(m.rect);
        setWindowFlag(Qt::FramelessWindowHint);
        setGeometry(all);
        show();
    }
    relayoutMonitors();
    layoutScreens();
    emit monitorsChanged();
}

void Shell::relayoutMonitors() {
    if (!multi_) {
        desktop_->setAreas({});
        return;
    }
    const QList<MonitorInfo> mons = hostMonitorInfos();
    QWidget* vp = desktop_->viewport();
    const int th = fullscreenMode_ ? 0 : taskBar_->height();
    QList<DesktopArea> areas;
    for (const MonitorInfo& m : mons) {
        DesktopArea a;
        a.name = m.name;
        a.primary = m.primary;
        a.rect = QRect(vp->mapFromGlobal(m.rect.topLeft()), m.rect.size());
        a.work = a.rect;
        if (m.primary) {
            a.work.setBottom(a.rect.bottom() - th);
        }
        areas.append(a);
    }
    desktop_->setAreas(areas);
    syncTaskbar();
}

QRect Shell::primaryWorkRect() const {
    for (const MonitorInfo& m : hostMonitorInfos()) {
        if (!m.primary) continue;
        QRect r = m.rect;
        if (multi_ && !fullscreenMode_) r.setBottom(r.bottom() - taskBar_->height());
        return r;
    }
    return QRect(mapToGlobal(QPoint(0, 0)), size());
}

QJsonObject Shell::monitorsEvent() const {
    QJsonArray list;
    QString primary;
    for (const MonitorInfo& m : hostMonitorInfos()) {
        list.append(QJsonObject{{"name", m.name}, {"x", m.rect.x()}, {"y", m.rect.y()}, {"width", m.rect.width()}, {"height", m.rect.height()}, {"primary", m.primary}});
        if (m.primary) primary = m.name;
    }
    return {{"event", "monitors"}, {"monitors", list}, {"primary", primary}};
}

QPoint Shell::dialogCenter(QWidget* parent) {
    if (parent) if (auto* shell = qobject_cast<Shell*>(parent->window())) return shell->primaryWorkRect().center();
    for (QWidget* w : QApplication::topLevelWidgets()) if (auto* shell = qobject_cast<Shell*>(w)) return shell->primaryWorkRect().center();   // without a parent: the shell's primary display
    return parent ? parent->mapToGlobal(parent->rect().center()) : QPoint();
}

QRect Shell::primaryLocalRect() const {
    if (multi_) for (const MonitorInfo& m : hostMonitorInfos()) if (m.primary) return QRect(mapFromGlobal(m.rect.topLeft()), m.rect.size());
    return rect();
}

// The splash screen and full-screen views (login etc.) cover only the primary display, so their content is in the middle of it; the other displays are covered with black
void Shell::layoutScreens() {
    const QRect pr = primaryLocalRect();
    const QList<ScreenWidget*> screens = findChildren<ScreenWidget*>(QString(), Qt::FindDirectChildrenOnly);
    if (splash_) splash_->setGeometry(pr);
    for (ScreenWidget* screen : screens) screen->setGeometry(pr);
    const bool cover = multi_ && (!screens.isEmpty() || (splash_ && splash_->isVisible()));
    if (cover) {
        if (!curtain_) {
            curtain_ = new QWidget(this);
            curtain_->setStyleSheet("background: black;");
        }
        curtain_->setGeometry(rect());
        curtain_->show();
        curtain_->raise();
        for (ScreenWidget* screen : screens) screen->raise();
        if (splash_) splash_->raise();
    } else if (curtain_) {
        curtain_->hide();
    }
}

void Shell::resizeEvent(QResizeEvent* event) {
    QWidget::resizeEvent(event);
    layoutScreens();
    syncTaskbar();
}

void Shell::addScreen(ScreenWidget* screen) {
    screen->setParent(this);
    screen->setGeometry(primaryLocalRect());
    screen->start();
    // The keyboard belongs to the full-screen view (e.g. a module's search palette): the program's window loses the focus and gets it back when the last view closes
    if (findChildren<ScreenWidget*>(QString(), Qt::FindDirectChildrenOnly).size() <= 1 && frames_->active()) focusBeforeScreen_ = frames_->active();
    frames_->activate(nullptr);
    connect(screen, &QObject::destroyed, this, [this] {   // the cover away when there are no more views
        QTimer::singleShot(0, this, [this] {
            layoutScreens();
            if (findChildren<ScreenWidget*>(QString(), Qt::FindDirectChildrenOnly).isEmpty() && focusBeforeScreen_ && focusBeforeScreen_->isVisible()
                && !focusBeforeScreen_->isMinimized() && !frames_->active())
                frames_->activate(focusBeforeScreen_);
            focusBeforeScreen_.clear();
        });
    });
    layoutScreens();
    if (splash_ && splash_->isVisible()) screen->stackUnder(splash_);   // the splash screen fades first
}

void Shell::setStartMenu(ClientConnection* client, const QList<MenuEntry>& entries) { taskBar_->setStartMenu(client, entries); }

void Shell::prewarm() {
    {   // window frame: the QML frame, the native window and the container are created and closed before anything is shown
        auto* content = new QWidget;
        auto* lay = new QVBoxLayout(content);
        lay->setContentsMargins(0, 0, 0, 0);
        // a native container only on X11, where window management uses it (elsewhere it would mess up the handling of native windows)
        lay->addWidget(QGuiApplication::platformName() == "xcb" ? QWidget::createWindowContainer(new QWindow, content) : new QWidget);
        FrameWindow* sub = addWindow(content, QString(), QSize(200, 120), true, false, true, false, false);   // not shown or activated
        sub->winId();   // the native window is created (X resources, QML view), but not mapped
        delete sub;   // at once, not deleteLater: does not stay active or show in the taskbar
    }
    // The menu's QML comes from the module only when the Java application has connected: warmed up as soon as it arrives (once)
    auto warmed = std::make_shared<bool>(false);
    connect(&ShellQml::instance(), &ShellQml::changed, this, [this, warmed](const QString& target) {
        if (target != "startmenu" || *warmed) return;
        *warmed = true;
        QTimer::singleShot(0, this, [this] { taskBar_->prewarmStartMenu(); });
    });
}

QJsonArray Shell::debugStartMenu() const { return taskBar_->startMenuJson(); }

bool Shell::debugTriggerStart(const QString& id) { return taskBar_->debugTriggerStart(id); }

void Shell::clientGone(ClientConnection* client) {
    taskBar_->removeStartMenu(client);
    subscribeTaskMenu(client, false);
    ShellQml::instance().remove(client);   // the module's QML layers are removed; the previous layer or the fallback comes back
}

// --- Theme and testing --------------------------------------------------------------------------

void Shell::applyFont() {
    const Theme& t = Theme::instance();
    QFont f = baseFont_;
    if (!t.fontFamily().isEmpty()) f.setFamily(t.fontFamily());
    if (t.fontSize() > 0) f.setPointSize(t.fontSize());
    if (f != QApplication::font()) QApplication::setFont(f);
}


void Shell::setScreenMargins(const QMargins& m) {
    margins_ = m;
    if (!fullscreenMode_) layout()->setContentsMargins(m);
}

void Shell::setFullscreenMode(bool on) {
    if (on == fullscreenMode_) return;
    fullscreenMode_ = on;
    taskBar_->setHiddenForFullscreen(on);
    layout()->setContentsMargins(on ? QMargins() : margins_);
    relayoutMonitors();
    syncTaskbar();
}

void Shell::setWindowManager(WindowManager* wm) {
    wm_ = wm;
    if (wm) connect(this, &Shell::monitorsChanged, wm, [wm] { emit wm->wmEvent(wm->area()); });   // changing the primary display changes the windows' work area
    if (!wm || !trayEnabled_) return;
    // An XEmbed notification area for old programs (Wine, old GTK/Qt): the icons are embedded on top of the taskbar's QML
    connect(wm, &WindowManager::trayIconDocked, this, [this, wm](quint32 icon) {
        QWidget* w = taskBar_->addEmbed(icon, wm->trayIconTitle(icon), wm->trayIconIsArgb(icon));
        wm->embedTrayIcon(icon, quint32(w->winId()), 24);
    });
    connect(wm, &WindowManager::trayIconGone, this, [this](quint32 icon) { taskBar_->removeEmbed(icon); });
    connect(wm, &WindowManager::trayIconImage, this, [this](quint32 icon, const QImage& image) { taskBar_->setEmbedImage(icon, image); });
    wm->startTray();
}

void Shell::startTray() {
    trayEnabled_ = true;
    if (tray_) return;
    tray_ = new TrayHost(this);
    connect(tray_, &TrayHost::changed, this, [this] { taskBar_->setTray(tray_->model()); });
    connect(tray_, &TrayHost::menuReady, this, [this](int id, const QList<MenuEntry>& entries, const QPoint& pos) {
        objects_->popupMenu(pos, entries, [this, id](int, const MenuEntry& e) { if (tray_) tray_->menuClick(id, e.id.toInt()); });
        if (QmlView* v = objects_->contextMenuView()) connect(v, &QObject::destroyed, tray_, &TrayHost::menuClosed);
    });
    connect(tray_, &TrayHost::menuChanged, this, [this](int id, const QPoint& pos) {   // the open menu was updated: fetched again only if it is still open
        if (objects_->contextMenuView()) tray_->contextMenu(id, pos);
    });
    connect(taskBar_, &TaskBar::trayRequested, this, [this](int id, const QString& button, const QPoint& pos, int delta) {
        if (button == "left") tray_->activate(id, pos);
        else if (button == "middle") tray_->secondaryActivate(id, pos);
        else if (button == "right") tray_->contextMenu(id, pos);
        else if (button == "scroll") tray_->scroll(id, delta, false);
        else if (button == "hscroll") tray_->scroll(id, delta, true);
    });
    if (!tray_->start()) {
        qWarning() << "qonduit-host: no session bus found, the notification area is not in use";
        delete tray_;
        tray_ = nullptr;
    }
}

void Shell::debugTrayClick(int id, const QString& button, int delta) {
    emit taskBar_->trayRequested(id, button, QPoint(10, 10), delta);   // the same route as the QML bar's and the fallback bar's button
}

QJsonObject Shell::debugTray() const {
    return {{"event", "debug_tray"}, {"running", tray_ && tray_->running()}, {"mode", tray_ ? tray_->mode() : QString()},
            {"items", tray_ ? QJsonArray::fromVariantList(tray_->model()) : QJsonArray()}};
}

QmlView* Shell::debugFrame(const QString& which) const {
    FrameWindow* sub = nullptr;
    if (which.isEmpty()) sub = frames_->active();
    else for (FrameWindow* s : frames_->frames()) if (s->windowTitle() == which) sub = s;
    auto* frame = sub ? qobject_cast<WindowFrame*>(sub->widget()) : nullptr;
    return frame ? frame->titleView() : nullptr;
}

QmlView* Shell::debugQml(const QString& which) const {
    if (which.startsWith("frame")) return debugFrame(which.mid(6));   // "frame" = the active one, "frame:<title>"
    return which == "rename" ? objects_->renameView() : which == "newname" ? objects_->nameDialogView() : which == "dialog" ? QmlDialog::lastView() : which == "wallpaper" ? desktop_->wallpaperView() : which == "dragghost" ? objects_->ghostView() : which == "tooltip" ? objects_->tooltipView() : which == "contextmenu" ? objects_->contextMenuView() : which == "iconpane" ? objects_->rootPane()->paneView() : taskBar_->debugQml(which); }

QJsonObject Shell::debugUi() const {
    return {{"event", "debug_ui"}, {"taskbar", taskBar_->debugInfo()}, {"font", QApplication::font().family()},
            {"font_size", QApplication::font().pointSize()}, {"wallpaper", Theme::instance().wallpaper().type},
            {"wallpaper_loaded", !Theme::instance().wallpaperImage().isNull()}};
}

// Named styles (the component field `style`): the look comes from the theme, so a module can change it without C++.
// The selector is the dynamic property pkstyle, which UiBuilder sets.
void Shell::applyAppStyle() {
    static const char* kStyle = R"(
QLabel[pkstyle="clock_big"] { color: @text@; font-size: @clock_big_size@; font-weight: 300; background: transparent; }
QLabel[pkstyle="clock_small"] { color: @text_muted@; font-size: 22px; background: transparent; }
QLabel[pkstyle="title"] { color: @text@; font-size: 24px; font-weight: bold; background: transparent; }
QLabel[pkstyle="subtitle"], QLabel[pkstyle="muted"] { color: @text_muted@; font-size: 12px; background: transparent; }
QLabel[pkstyle="text"] { color: @text@; background: transparent; }
QLabel[pkstyle="error"] { color: @error@; font-size: 13px; background: transparent; }
QLabel[pkstyle="welcome"] { color: @text@; font-size: 30px; background: transparent; }
QWidget[pkstyle="card"] { background: @card_bg@; border: 1px solid @card_border@; border-radius: @card_radius@; }
QLineEdit[pkstyle="field"] { background: @field_bg@; color: @text@; border: 1px solid @field_border@;
                             border-radius: @control_radius@; padding: 0 14px; min-height: 40px; font-size: 15px;
                             selection-background-color: @accent@; }
QLineEdit[pkstyle="field"]:focus { border: 1px solid @accent@; background: @field_bg_focus@; }
QPushButton[pkstyle="primary"] { background: @accent@; color: white; border: none; border-radius: @control_radius@;
                                 min-height: 42px; font-weight: bold; font-size: 14px; }
QPushButton[pkstyle="primary"]:hover { background: @accent_hover@; }
QPushButton[pkstyle="primary"]:disabled { background: @button_disabled@; }
QPushButton[pkstyle="link"] { background: transparent; color: @text_muted@; border: none; font-size: 13px; padding: 6px; }
QPushButton[pkstyle="link"]:hover { color: @text@; }
QPushButton[pkstyle="bottom_button"] { background: transparent; color: @text_muted@; border: none; border-radius: 10px;
                                       padding: 8px 14px; font-size: 14px; }
QPushButton[pkstyle="bottom_button"]:hover { background: @taskbar_hover@; color: @text@; }
)";
    qApp->setStyleSheet(Theme::instance().style(QString::fromUtf8(kStyle)));
}
