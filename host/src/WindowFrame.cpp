#include "WindowFrame.h"

#include "FrameWindow.h"
#include "QmlView.h"
#include "Shell.h"
#include "ShellQml.h"
#include "Theme.h"

#include <QApplication>
#include <QDateTime>
#include <QJsonObject>
#include <QMdiArea>
#include <QMdiArea>
#include <QMouseEvent>
#include <QGuiApplication>
#include <QPainter>
#include <QScreen>
#include <QVBoxLayout>

namespace {
QList<QRect> g_monitors;
QString g_primary;
}  // namespace

QList<MonitorInfo> hostMonitorInfos() {
    QList<MonitorInfo> out;
    if (!g_monitors.isEmpty()) {
        for (int i = 0; i < g_monitors.size(); ++i) out.append({QString("M%1").arg(i + 1), g_monitors[i], false});
    } else {
        for (QScreen* sc : QGuiApplication::screens()) out.append({sc->name(), sc->geometry(), sc == QGuiApplication::primaryScreen()});
    }
    int chosen = -1;
    for (int i = 0; i < out.size(); ++i) if (!g_primary.isEmpty() && out[i].name == g_primary) chosen = i;
    if (chosen < 0) for (int i = 0; i < out.size(); ++i) if (out[i].primary) { chosen = i; break; }
    if (chosen < 0 && !out.isEmpty()) chosen = 0;
    for (int i = 0; i < out.size(); ++i) out[i].primary = i == chosen;
    return out;
}

void setPrimaryMonitor(const QString& name) { g_primary = name; }

QString primaryMonitorName() {
    for (const MonitorInfo& m : hostMonitorInfos()) if (m.primary) return m.name;
    return QString();
}

QList<QRect> hostMonitors() {
    if (!g_monitors.isEmpty()) return g_monitors;
    QList<QRect> out;
    for (QScreen* sc : QGuiApplication::screens()) out << sc->geometry();
    return out;
}

void setHostMonitors(const QList<QRect>& monitors) { g_monitors = monitors; }

bool isZoomed(FrameWindow* sub) { return sub && sub->property("pk_zoomed").toBool(); }

QRect monitorAt(QMdiArea* desktop, const QPoint& p) {
    if (auto* d = qobject_cast<Desktop*>(desktop)) {   // a desktop on several displays: the display's work area (on the primary display without the taskbar)
        if (!d->areas().isEmpty()) {
            const DesktopArea* best = &d->areas().first();
            for (const DesktopArea& a : d->areas()) if (a.rect.contains(p)) { best = &a; break; }
            return best->work;
        }
    }
    QWidget* vp = desktop->viewport();
    const QList<QRect> mons = hostMonitors();
    if (mons.size() <= 1) return vp->rect();
    QRect best;
    for (const QRect& m : mons) {
        const QRect local(vp->mapFromGlobal(m.topLeft()), m.size());
        if (local.contains(p)) { best = local; break; }
        if (best.isNull()) best = local;
    }
    return best.intersected(vp->rect());
}

// Maximizing: the window fills the display (the work area) it is on; restoring remembers the previous size and position
// The whole display (not only the work area) in viewport coordinates: the place of a full-screen window; the taskbar is hidden then
QRect monitorFullAt(QMdiArea* desktop, const QPoint& p) {
    QWidget* vp = desktop->viewport();
    const QList<MonitorInfo> mons = hostMonitorInfos();
    QRect best;
    for (const MonitorInfo& m : mons) {
        const QRect local(vp->mapFromGlobal(m.rect.topLeft()), m.rect.size());
        if (local.contains(p)) return local;
        if (best.isNull()) best = local;
    }
    return best.isNull() ? vp->rect() : best;
}

void zoomSub(FrameWindow* sub, bool on, QMdiArea* desktop, bool full) {
    if (!sub) return;
    if (on) {
        if (sub->isMinimized() || sub->isHidden()) { sub->showNormal(); sub->show(); }
        if (!sub->property("pk_zoomed").toBool()) sub->setProperty("pk_restore", sub->geometry());
        const QRect rect = full ? monitorFullAt(desktop, sub->geometry().center()) : monitorAt(desktop, sub->geometry().center());
        sub->setProperty("pk_zoomed", true);
        sub->setProperty("pk_wm_resize", QDateTime::currentMSecsSinceEpoch());
        sub->setGeometry(rect);
        emit sub->windowStateChanged(Qt::WindowNoState, Qt::WindowMaximized);
    } else if (sub->property("pk_zoomed").toBool()) {
        sub->setProperty("pk_zoomed", false);
        sub->setProperty("pk_wm_resize", QDateTime::currentMSecsSinceEpoch());
        sub->setGeometry(sub->property("pk_restore").toRect());
        emit sub->windowStateChanged(Qt::WindowMaximized, Qt::WindowNoState);
    } else {
        sub->showNormal();
    }
}

// The left or right half of the display (the same computation for snapping at the edge while dragging and in the taskbar's menu)
static QRect halfOf(const QRect& mon, bool left) {
    return left ? QRect(mon.left(), mon.top(), mon.width() / 2, mon.height())
                : QRect(mon.left() + mon.width() / 2, mon.top(), mon.width() - mon.width() / 2, mon.height());
}

void snapSub(FrameWindow* sub, bool left, QMdiArea* desktop) {
    if (!sub) return;
    if (sub->isMinimized() || sub->isHidden()) { sub->showNormal(); sub->show(); }
    if (isZoomed(sub)) zoomSub(sub, false, desktop);
    sub->setGeometry(halfOf(monitorAt(desktop, sub->geometry().center()), left));
}

namespace {
constexpr int kMinW = 140, kMinH = 80;
enum Edge { Left = 1, Top = 2, Right = 4, Bottom = 8 };
}  // namespace

WindowFrame::WindowFrame(FrameRegistry* registry, QWidget* content, QmlView* title, int border, int titleHeight)
    : reg_(registry), title_(title), border_(border), titleHeight_(titleHeight) {
    setMouseTracking(true);
    // The frame's whole surface (border and title bar) is QML: the view covers the whole frame beneath the content, and the content is placed inside the borders and the title.
    // At the border the QML does not take the mouse, so the event comes to the frame (resizing from the edges).
    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(border, border + titleHeight, border, border);
    lay->setSpacing(0);
    title->setParent(this);
    title->setGeometry(rect());
    title->lower();
    lay->addWidget(content, 1);
    connect(&Theme::instance(), &Theme::changed, this, &WindowFrame::refresh);
    connect(&Strings::instance(), &Strings::changed, this, &WindowFrame::refresh);   // the tooltips change with the language
    connect(registry, &FrameRegistry::activated, this, &WindowFrame::refresh);
}

WindowFrame* WindowFrame::create(FrameRegistry* registry, QWidget* content, const QString& qml, const QVariantMap& extra) {
    const int border = qBound(0, extra.value("border", 4).toInt(), 20);
    const int titleHeight = qBound(16, extra.value("titleHeight", 30).toInt(), 80);
    QVariantMap initial = extra;   // the first evaluation needs the colors and the state before the frame is attached to the window
    QVariantMap colors;
    for (const char* k : {"frame_active", "frame_active_text", "frame_inactive", "frame_inactive_text", "accent"})
        colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
    initial.insert("colors", colors);
    initial.insert("title", QString());
    initial.insert("active", false);
    initial.insert("maximized", false);
    initial.insert("titleHeight", titleHeight);
    initial.insert("border", border);
    initial.insert("texts", QVariantMap{{"minimize", uiText("window.minimize")}, {"maximize", uiText("window.maximize")}, {"restore", uiText("window.restore")}, {"close", uiText("window.close")}});
    auto* view = new QmlView(nullptr, "windowframe", initial);
    ShellQml::instance().watch(view, "windowframe");
    QString err;
    if (!view->load(qml, &err)) {
        ShellQml::instance().reportError("windowframe", err);
        delete view;
        return nullptr;
    }
    view->setMinimumSize(0, 0);
    auto* frame = new WindowFrame(registry, content, view, border, titleHeight);
    connect(view, &QmlView::qmlEvent, frame, [frame](const QString& name, const QJsonValue& value) {
        FrameWindow* sub = frame->sub_;
        if (!sub) return;
        const QJsonObject o = value.toObject();
        if (name == "activate") {
            frame->reg_->activate(sub);
        } else if (name == "move") {
            if (!sub->isMaximized()) {
                sub->setProperty("pk_zoomed", false);   // the user moves it: no longer filling the display
                sub->move(sub->pos() + QPoint(o.value("dx").toInt(), o.value("dy").toInt()));
            }
        } else if (name == "moveEnd") {   // the drag ended at the display's edge: snapping (left/right half, at the top maximizing); with several displays by the display
            if (isZoomed(sub)) return;
            QWidget* vp = frame->reg_->viewport();
            const QPoint v = vp->mapFromGlobal(frame->title_->mapToGlobal(QPoint(o.value("x").toInt(), o.value("y").toInt())));
            const QRect mon = monitorAt(frame->reg_->desktop(), v);
            if (v.y() <= mon.top() + 2) zoomSub(sub, true, frame->reg_->desktop());
            else if (v.x() <= mon.left() + 2) sub->setGeometry(halfOf(mon, true));
            else if (v.x() >= mon.right() - 2) sub->setGeometry(halfOf(mon, false));
        } else if (name == "minimize") {
            sub->showMinimized();
        } else if (name == "maximize") {
            zoomSub(sub, !isZoomed(sub), frame->reg_->desktop());
        } else if (name == "close") {
            sub->close();
        } else if (name == "menu") {   // a right click on the title bar: the window's menu (Shell asks the module for the contents)
            frame->reg_->requestMenu(sub, frame->title_->mapToGlobal(QPoint(o.value("x").toInt(), o.value("y").toInt())));
        }
    });
    return frame;
}

void WindowFrame::attach(FrameWindow* sub) {
    sub_ = sub;
    sub->installEventFilter(this);   // hiding and showing (minimizing) change the activity
    connect(sub, &QWidget::windowTitleChanged, this, &WindowFrame::refresh);
    connect(sub, &FrameWindow::windowStateChanged, this, &WindowFrame::refresh);
    refresh();
}

QVariantMap WindowFrame::data() const {
    QVariantMap colors;
    for (const char* k : {"frame_active", "frame_active_text", "frame_inactive", "frame_inactive_text", "accent"})
        colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
    const bool active = sub_ && reg_->active() == sub_ && sub_->isVisible();
    const QVariantMap texts{{"minimize", uiText("window.minimize")}, {"maximize", uiText("window.maximize")}, {"restore", uiText("window.restore")},
                            {"close", uiText("window.close")}};
    return {{"colors", colors}, {"texts", texts}, {"titleHeight", titleHeight_}, {"border", border_}, {"title", sub_ ? sub_->windowTitle() : QString()}, {"active", active},
            {"maximized", isZoomed(sub_)}};
}

void WindowFrame::setChrome(bool on) {
    title_->setVisible(on);
    layout()->setContentsMargins(on ? border_ : 0, on ? border_ + titleHeight_ : 0, on ? border_ : 0, on ? border_ : 0);
    update();
}

void WindowFrame::reload(const QString& qml, const QVariantMap& extra) {
    QString err;
    if (!title_->load(qml, &err)) ShellQml::instance().reportError("windowframe", err);
    title_->mergeData(extra);
    refresh();
}

void WindowFrame::refresh() {
    const QVariantMap d = data();
    title_->setBackground(Theme::instance().color(d.value("active").toBool() ? "frame_active" : "frame_inactive"));
    title_->mergeData(d);
    update();
}

void WindowFrame::resizeEvent(QResizeEvent*) { title_->setGeometry(rect()); }

int WindowFrame::edgesAt(const QPoint& pos) const {
    if (isZoomed(sub_)) return 0;
    const int g = qMax(border_, 6);   // at least 6 px of grip in the corners
    int e = 0;
    if (pos.x() < g) e |= Left;
    if (pos.x() >= width() - g) e |= Right;
    if (pos.y() < g) e |= Top;
    if (pos.y() >= height() - g) e |= Bottom;
    return e;
}

void WindowFrame::updateCursor(int e) {
    if (e == (Left | Top) || e == (Right | Bottom)) setCursor(Qt::SizeFDiagCursor);
    else if (e == (Right | Top) || e == (Left | Bottom)) setCursor(Qt::SizeBDiagCursor);
    else if (e & (Left | Right)) setCursor(Qt::SizeHorCursor);
    else if (e & (Top | Bottom)) setCursor(Qt::SizeVerCursor);
    else unsetCursor();
}

void WindowFrame::mousePressEvent(QMouseEvent* ev) {
    if (!sub_ || ev->button() != Qt::LeftButton) return;
    reg_->activate(sub_);
    edges_ = edgesAt(ev->pos());
    if (edges_) sub_->setProperty("pk_zoomed", false);
    sub_->setProperty("pk_resizing", edges_ != 0);   // the user is resizing: the client's own resize must not contest it (WindowManager)
    pressGlobal_ = ev->globalPosition().toPoint();
    pressGeometry_ = sub_->geometry();
}

void WindowFrame::mouseMoveEvent(QMouseEvent* ev) {
    if (!sub_) return;
    if (!(ev->buttons() & Qt::LeftButton) || !edges_) {
        updateCursor(edgesAt(ev->pos()));
        return;
    }
    const QPoint d = ev->globalPosition().toPoint() - pressGlobal_;
    QRect r = pressGeometry_;
    // The minimum and maximum size: the frame's own minimum, the program's WM_NORMAL_HINTS (sub's min/max)
    const int minW = qMax(kMinW, sub_->minimumWidth()), minH = qMax(kMinH, sub_->minimumHeight());
    const int maxW = sub_->maximumWidth(), maxH = sub_->maximumHeight();
    if (edges_ & Left) r.setLeft(qBound(r.right() - maxW + 1, r.left() + d.x(), r.right() - minW + 1));
    if (edges_ & Right) r.setRight(qBound(r.left() + minW - 1, r.right() + d.x(), r.left() + maxW - 1));
    if (edges_ & Top) r.setTop(qBound(r.bottom() - maxH + 1, r.top() + d.y(), r.bottom() - minH + 1));
    if (edges_ & Bottom) r.setBottom(qBound(r.top() + minH - 1, r.bottom() + d.y(), r.top() + maxH - 1));
    if (constrain_) {   // increments and aspect ratio: the opposite edge stays in place
        const QSize want = constrain_(r.size());
        if (edges_ & Left) r.setLeft(r.right() - want.width() + 1); else r.setWidth(want.width());
        if (edges_ & Top) r.setTop(r.bottom() - want.height() + 1); else r.setHeight(want.height());
    }
    sub_->setProperty("pk_wm_resize", QDateTime::currentMSecsSinceEpoch());   // the user's drag decides the size
    sub_->setGeometry(r);
}

void WindowFrame::mouseReleaseEvent(QMouseEvent*) {
    edges_ = 0;
    if (sub_) {
        sub_->setProperty("pk_resizing", false);
        sub_->setProperty("pk_wm_resize", QDateTime::currentMSecsSinceEpoch());
    }
}

void WindowFrame::leaveEvent(QEvent*) { if (!edges_) unsetCursor(); }

bool WindowFrame::eventFilter(QObject* o, QEvent* e) {
    if (o == sub_ && (e->type() == QEvent::Hide || e->type() == QEvent::Show)) QMetaObject::invokeMethod(this, &WindowFrame::refresh, Qt::QueuedConnection);
    return QWidget::eventFilter(o, e);
}

bool WindowFrame::resizeBy(int dw, int dh) {
    if (!sub_ || isZoomed(sub_)) return false;
    const int minW = qMax(kMinW, sub_->minimumWidth()), minH = qMax(kMinH, sub_->minimumHeight());
    const int maxW = sub_->maximumWidth(), maxH = sub_->maximumHeight();
    QSize want(qBound(minW, sub_->width() + dw, maxW), qBound(minH, sub_->height() + dh, maxH));
    if (constrain_) want = constrain_(want);
    sub_->setProperty("pk_wm_resize", QDateTime::currentMSecsSinceEpoch());
    sub_->setGeometry(QRect(sub_->pos(), want));
    return true;
}
