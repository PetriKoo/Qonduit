#include "ShellInternal.h"

namespace {

const char* kTaskBarStyle = R"(
#taskbar { background: @taskbar_bg@; border-top: 1px solid @taskbar_border@; }
#taskbar QPushButton { color: @taskbar_text@; background: transparent; border: none; border-radius: 8px;
                       padding: 6px 14px; font-size: 13px; }
#taskbar QPushButton:hover { background: @taskbar_hover@; }
#taskbar QPushButton[active="true"] { background: @taskbar_active@; border-bottom: 3px solid @accent@; }
#taskbar QLabel { color: @taskbar_text@; }
#taskbar QLabel#notice { color: @notice@; }
)";

}  // namespace

TaskBar::TaskBar(Desktop* desktop, FrameRegistry* frames, const QString& socketPath, const QPixmap& mark, const QString& specDir, QWidget* parent)
    : QWidget(parent), desktop_(desktop), frames_(frames), socketPath_(socketPath), specDir_(specDir) {
    setObjectName("taskbar");
    setAttribute(Qt::WA_StyledBackground, true);

    auto* lay = new QHBoxLayout(this);
    lay->setContentsMargins(8, 0, 16, 0);
    lay->setSpacing(6);

    start_ = new QPushButton;
    if (!mark.isNull()) start_->setIcon(QIcon(mark.scaled(24, 24, Qt::KeepAspectRatio, Qt::SmoothTransformation)));
    start_->setIconSize(QSize(24, 24));
    start_->setCursor(Qt::PointingHandCursor);
    QFont bold = start_->font();
    bold.setBold(true);
    start_->setFont(bold);
    connect(start_, &QPushButton::clicked, this, &TaskBar::showStartMenu);
    lay->addWidget(start_);

    ws_ = new QWidget;   // workspace buttons
    wsLayout_ = new QHBoxLayout(ws_);
    wsLayout_->setContentsMargins(0, 0, 0, 0);
    wsLayout_->setSpacing(2);
    ws_->hide();
    lay->addWidget(ws_);

    tasks_ = new QWidget;
    tasksLayout_ = new QHBoxLayout(tasks_);
    tasksLayout_->setContentsMargins(0, 0, 0, 0);
    tasksLayout_->setSpacing(6);
    lay->addWidget(tasks_, 1);

    trayBox_ = new QWidget;
    auto* trayLay = new QHBoxLayout(trayBox_);
    trayLay->setContentsMargins(0, 0, 0, 0);
    trayLay->setSpacing(2);
    trayBox_->hide();
    lay->addWidget(trayBox_);

    notice_ = new QLabel;
    notice_->setObjectName("notice");
    notice_->hide();
    lay->addWidget(notice_);

    clock_ = new QLabel;
    clock_->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
    lay->addWidget(clock_);
    auto* clockTimer = new QTimer(this);
    connect(clockTimer, &QTimer::timeout, this, &TaskBar::updateClock);
    clockTimer->start(1000);

    // The QML bar replaces the widgets if spec/qml/taskbar.qml loads; otherwise the widgets stay in use
    if (!mark.isNull()) {
        QByteArray png;
        QBuffer buf(&png);
        buf.open(QIODevice::WriteOnly);
        mark.scaled(48, 48, Qt::KeepAspectRatio, Qt::SmoothTransformation).save(&buf, "PNG");
        markUrl_ = "data:image/png;base64," + QString::fromLatin1(png.toBase64());
    }
    connect(&ShellQml::instance(), &ShellQml::changed, this, [this](const QString& target) { if (target == "taskbar") syncQml(); });

    // Updates of the window buttons are merged, so not every state change rebuilds the bar
    rebuildTimer_ = new QTimer(this);
    rebuildTimer_->setSingleShot(true);
    rebuildTimer_->setInterval(0);
    connect(rebuildTimer_, &QTimer::timeout, this, &TaskBar::rebuild);
    connect(frames_, &FrameRegistry::activated, this, &TaskBar::scheduleRebuild);
    connect(frames_, &FrameRegistry::listChanged, this, &TaskBar::scheduleRebuild);

    noticeTimer_ = new QTimer(this);
    noticeTimer_->setSingleShot(true);
    connect(noticeTimer_, &QTimer::timeout, this, [this] {
        notice_->hide();
        if (qml_) { noticeText_.clear(); qml_->mergeData({{"notice", QString()}}); }
    });

    // The look and the texts update when a module changes the theme or the string pack
    connect(&Theme::instance(), &Theme::changed, this, &TaskBar::applyTheme);
    connect(&Strings::instance(), &Strings::changed, this, &TaskBar::applyTheme);
    applyTheme();
}

void TaskBar::applyTheme() {
    const Theme& t = Theme::instance();
    setStyleSheet(t.style(kTaskBarStyle));
    setFixedHeight(t.metric("taskbar_height"));
    start_->setText("  " + uiText("taskbar.start"));
    // Parts of the taskbar can be hidden with the theme's flags
    setVisible(t.flag("taskbar_visible") && !fsHidden_);
    start_->setVisible(t.flag("taskbar_start"));
    tasks_->setVisible(t.flag("taskbar_windows"));
    ws_->setVisible(wsCount_ > 1 && t.flag("taskbar_windows"));
    clock_->setVisible(t.flag("taskbar_clock"));
    trayBox_->setVisible(!qml_ && !trayModel_.isEmpty());
    if (qml_) {
        start_->hide(); tasks_->hide(); ws_->hide(); clock_->hide(); trayBox_->hide();   // the QML draws these
        qml_->setBackground(t.color("taskbar_bg"));
        pushData();
    }
    updateClock();
}

void TaskBar::setWorkspaces(int count, int current, const QStringList& names) {
    wsCount_ = count;
    wsCurrent_ = current;
    wsNames_ = names;
    if (qml_) { pushWorkspaces(); return; }
    while (QLayoutItem* item = wsLayout_->takeAt(0)) {
        delete item->widget();
        delete item;
    }
    for (int i = 0; i < count && count > 1; ++i) {
        auto* b = new QPushButton(i < names.size() && !names[i].isEmpty() ? names[i] : QString::number(i + 1));
        b->setProperty("active", i == current);
        b->setCursor(Qt::PointingHandCursor);
        connect(b, &QPushButton::clicked, this, [this, i] { emit workspaceRequested(i); });
        wsLayout_->addWidget(b);
    }
    ws_->setVisible(count > 1 && Theme::instance().flag("taskbar_windows"));
}

void TaskBar::updateClock() {
    if (qml_) return;   // the QML bar's clock texts come from the module
    const QLocale locale(uiText("locale"));
    const QDateTime now = QDateTime::currentDateTime();
    const QString text = QString("<b>%1</b><br><span style='font-size:11px;color:%3'>%2</span>")
                             .arg(locale.toString(now, uiText("clock.time_format")), locale.toString(now, uiText("clock.date_format")),
                                  Theme::instance().color("taskbar_text_muted").name());
    if (clock_->text() != text) clock_->setText(text);
}

QJsonObject TaskBar::debugInfo() const {
    if (qml_) {
        const Theme& t = Theme::instance();
        const QVariantMap d = qml_->rootProperty("d").toMap();
        return {{"start", d.value("startText").toString().trimmed()}, {"height", height()},
                {"clock", qml_->rootProperty("clockTime").toString() + " " + qml_->rootProperty("clockDate").toString()},
                {"visible", !isHidden()}, {"start_visible", t.flag("taskbar_start")}, {"windows_visible", t.flag("taskbar_windows")},
                {"clock_visible", t.flag("taskbar_clock")}, {"start_menu", startMenuJson()}, {"qml", true}, {"tray_buttons", 0}};
    }
    return {{"start", start_->text().trimmed()}, {"height", height()}, {"clock", clock_->text()},
            {"visible", !isHidden()}, {"start_visible", !start_->isHidden()}, {"windows_visible", !tasks_->isHidden()},
            {"clock_visible", !clock_->isHidden()}, {"start_menu", startMenuJson()}, {"qml", false},
            {"tray_buttons", trayBox_->isHidden() ? 0 : trayBox_->layout()->count()}};
}

// The QML bar comes from the module (`set_shell_qml`, ShellQml): the host contains no look of its own. Without the module's QML the widgets are used.
void TaskBar::syncQml() {
    ShellQml& store = ShellQml::instance();
    const QString src = store.source("taskbar");
    auto* lay = static_cast<QHBoxLayout*>(layout());
    if (src.isEmpty()) {   // the module went away: back to the widgets
        if (!qml_) return;
        delete qml_;
        qml_ = nullptr;
        qmlSource_.clear();
        lay->setContentsMargins(8, 0, 16, 0);
        lay->setSpacing(6);
        applyTheme();
        rebuild();
        return;
    }
    QString err;
    if (!qml_) {
        auto* view = new QmlView(nullptr, "taskbar", {});
        store.watch(view, "taskbar");
        qml_ = view;
        applyTheme();   // the state (colors, flags, tasks) ready before the QML is created
        if (!view->load(src, &err)) {
            store.reportError("taskbar", err);
            qml_ = nullptr;
            delete view;
            return;
        }
        view->setMinimumSize(0, 0);
        lay->setContentsMargins(0, 0, 0, 0);
        lay->setSpacing(0);
        lay->addWidget(view, 1);
        connect(view, &QmlView::qmlEvent, this, [this](const QString& name, const QJsonValue& value) {
            const QJsonObject o = value.toObject();
            if (name == "start") showQmlStartMenu(o.value("x").toInt());
            else if (name == "task") {
                const int id = o.value("id").toInt(-1);
                if (id >= 0 && id < taskSubs_.size() && taskSubs_[id]) toggle(taskSubs_[id]);
            } else if (name == "taskMenu") {   // a right click on a window button (protocol 14)
                const int id = o.value("id").toInt(-1);
                if (id >= 0 && id < taskSubs_.size() && taskSubs_[id])
                    emit taskMenuRequested(taskSubs_[id], qml_->mapToGlobal(QPoint(o.value("x").toInt(), o.value("y").toInt())));
            } else if (name == "workspace") emit workspaceRequested(o.value("index").toInt());
            else if (name != "trayGeometry" && name != "tray") emit qmlEventForwarded(name, value);   // the module's own parts of the panel (launchers, meters…)
            else if (name == "trayGeometry") {
                setEmbedGeometry(quint32(o.value("id").toDouble()), QRect(o.value("x").toInt(), o.value("y").toInt(), o.value("w").toInt(), o.value("h").toInt()));
            } else if (name == "tray") {
                const QPoint global = qml_->mapToGlobal(QPoint(o.value("x").toInt(), o.value("y").toInt()));
                emit trayRequested(o.value("id").toInt(), o.value("button").toString(), global, o.value("delta").toInt());
            }
        });
    } else if (qmlSource_ != src) {
        if (!qml_->load(src, &err)) store.reportError("taskbar", err);
    }
    qmlSource_ = src;
    applyTheme();
    qml_->mergeData(store.data("taskbar"));
}

QmlView* TaskBar::debugQml(const QString& which) const {
    if (which == "taskbar") return qml_;
    if (which == "startmenu") return startPopup_;
    return nullptr;
}

// --- The QML bar's data (host.data) ---------------------------------------------------------------

void TaskBar::pushData() {
    const Theme& t = Theme::instance();
    QVariantMap colors;
    for (const char* key : {"taskbar_bg", "taskbar_border", "taskbar_text", "taskbar_text_muted", "taskbar_hover", "taskbar_active", "accent", "notice"})
        colors.insert(key, t.color(key).name(QColor::HexArgb));
    QVariantMap flags{{"visible", t.flag("taskbar_visible")}, {"start", t.flag("taskbar_start")}, {"windows", t.flag("taskbar_windows")},
                      {"clock", t.flag("taskbar_clock")}};
    qml_->mergeData(ShellQml::instance().data("taskbar"));
    qml_->mergeData({{"colors", colors}, {"flags", flags}, {"height", t.metric("taskbar_height")}, {"startText", uiText("taskbar.start")},
                     {"startIcon", markUrl_}, {"notice", noticeText_}});
    qml_->mergeData({{"tray", trayModel_}, {"trayNonce", ++trayNonce_}});
    pushTasks();
    pushWorkspaces();
}

void TaskBar::pushTasks() {
    QVariantList tasks;
    taskSubs_.clear();
    FrameWindow* active = frames_->active();
    for (FrameWindow* sub : frames_->frames()) {
        if (sub->property("pk_skip_taskbar").toBool() || sub->property("pk_ws_hidden").toBool()) continue;
        tasks.append(QVariantMap{{"id", int(taskSubs_.size())}, {"title", sub->windowTitle()}, {"active", sub == active && sub->isVisible()},
                                       {"urgent", sub->property("pk_urgent").toBool()}});
        taskSubs_.append(sub);
    }
    qml_->mergeData({{"tasks", tasks}, {"tasksNonce", ++tasksNonce_}});
}

void TaskBar::pushWorkspaces() {
    qml_->mergeData({{"workspaces", QVariantMap{{"count", wsCount_}, {"current", wsCurrent_}, {"names", wsNames_}}}, {"wsNonce", ++wsNonce_}});
}

void TaskBar::scheduleRebuild() { rebuildTimer_->start(); }

void TaskBar::notify(const QString& text) {
    if (qml_) {
        noticeText_ = text;
        qml_->mergeData({{"notice", text}});
        noticeTimer_->start(Theme::instance().timing("notice_duration"));
        return;
    }
    notice_->setText(text);
    notice_->show();
    noticeTimer_->start(Theme::instance().timing("notice_duration"));
}

void TaskBar::rebuild() {
    if (qml_) { pushTasks(); return; }
    while (QLayoutItem* item = tasksLayout_->takeAt(0)) {
        delete item->widget();
        delete item;
    }
    FrameWindow* active = frames_->active();
    for (FrameWindow* sub : frames_->frames()) {
        if (sub->property("pk_skip_taskbar").toBool() || sub->property("pk_ws_hidden").toBool()) continue;
        const QString title = fontMetrics().elidedText(sub->windowTitle(), Qt::ElideRight, 160);
        auto* b = new QPushButton(title);
        b->setProperty("active", sub == active && sub->isVisible());
        b->setCursor(Qt::PointingHandCursor);
        connect(b, &QPushButton::clicked, this, [this, guard = QPointer<FrameWindow>(sub)] {
            if (guard) toggle(guard);
        });
        b->setContextMenuPolicy(Qt::CustomContextMenu);
        connect(b, &QWidget::customContextMenuRequested, this, [this, b, guard = QPointer<FrameWindow>(sub)](const QPoint& p) {
            if (guard) emit taskMenuRequested(guard, b->mapToGlobal(p));
        });
        tasksLayout_->addWidget(b);
    }
    tasksLayout_->addStretch(1);
}

// A minimized one is brought back, the active one is minimized, another one is brought to the front
void TaskBar::toggle(FrameWindow* sub) {
    if (sub->isHidden() || sub->isMinimized()) {
        sub->showNormal();
        sub->show();
        frames_->activate(sub);
    } else if (sub == frames_->active()) {
        sub->showMinimized();
    } else {
        frames_->activate(sub);
    }
    scheduleRebuild();
}

void TaskBar::setHiddenForFullscreen(bool on) {
    fsHidden_ = on;
    setVisible(Theme::instance().flag("taskbar_visible") && !on);
}

bool TaskBar::debugTaskMenu(int row) {
    int i = 0;
    for (FrameWindow* sub : frames_->frames()) {   // the same rows as pushTasks() and rebuild()
        if (sub->property("pk_skip_taskbar").toBool() || sub->property("pk_ws_hidden").toBool()) continue;
        if (i++ != row) continue;
        emit taskMenuRequested(sub, (qml_ ? static_cast<QWidget*>(qml_) : this)->mapToGlobal(QPoint(10, 0)));
        return true;
    }
    return false;
}
