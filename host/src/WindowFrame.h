#pragma once

#include <QList>
#include <QPointer>
#include <QRect>
#include <functional>
#include <QVariantMap>
#include <QWidget>

class QMdiArea;
class FrameWindow;
class FrameRegistry;
class QmlView;

/// The host's displays (the desktop's global coordinates): the `--monitors` option or Qt's displays. With one display the list is one rectangle or empty.
QList<QRect> hostMonitors();
void setHostMonitors(const QList<QRect>& monitors);

/// A display with its name (desktops on several displays): `primary` is the primary display (taskbar and main icon pane).
struct MonitorInfo {
    QString name;
    QRect rect;   // global coordinates
    bool primary = false;
};
/// The displays with their names; with the `--monitors` option the names are M1, M2…; the primary display is the choice of {@link setPrimaryMonitor}, otherwise Qt's primary display (or the first).
QList<MonitorInfo> hostMonitorInfos();
/// Chooses the primary display by name (empty or unknown = the default).
void setPrimaryMonitor(const QString& name);
QString primaryMonitorName();
/// The window is maximized (Qt's maximize or, with several displays, "filling the display").
bool isZoomed(FrameWindow* sub);
/// Maximizes or restores the window: with one display Qt's maximize, with several the window fills the display it is on (restoring remembers the previous size and position).
void zoomSub(FrameWindow* sub, bool on, QMdiArea* desktop, bool full = false);
/// Snaps the window to the left or right half of the display it is on (a minimized one is restored and maximizing undone first).
void snapSub(FrameWindow* sub, bool left, QMdiArea* desktop);
/// The display (in the desktop viewport's coordinates) the given point (viewport coordinates) is on; with one display the whole viewport.
QRect monitorAt(QMdiArea* desktop, const QPoint& viewportPoint);

/// A window's (FrameWindow's) frame: the title bar is QML sent by the module (set_shell_qml, target windowframe; protocol 13.6), the border is drawn in the theme's color
/// (frame_active / frame_inactive). The host implements only the events: moving, resizing from the edges, minimizing, maximizing, closing and activation.
/// The content (`content`) is inside the frame; the window is a top-level FrameWindow of its own.
class WindowFrame : public QWidget {
    Q_OBJECT
public:
    /// Creates a frame for the content; returns null if the QML does not load (then Qt's own frame is used).
    static WindowFrame* create(FrameRegistry* registry, QWidget* content, const QString& qml, const QVariantMap& extra);

    /// Attaches the frame to the window (sub is the frame's parent after addSubWindow).
    void attach(FrameWindow* sub);
    QmlView* titleView() const { return title_; }

    /// An extra limiter for resizing (WM_NORMAL_HINTS: increments, aspect ratio): the outer size in, the allowed outer size out. Empty = no extra limits.
    void setConstrain(std::function<QSize(const QSize&)> fn) { constrain_ = std::move(fn); }

    /// Resizes the window by `dw`×`dh` (respecting the frame's own and the program's WM_NORMAL_HINTS limits); false if the window is maximized.
    bool resizeBy(int dw, int dh);

    /// Full-screen mode: the title bar and border hidden (false) or back (true).
    void setChrome(bool on);

    /// The module's QML changed: the title bar is reloaded (also for windows already open).
    void reload(const QString& qml, const QVariantMap& extra);

    /// The theme or the title changed: updates the QML's data.
    void refresh();

protected:
    void resizeEvent(QResizeEvent*) override;
    void mousePressEvent(QMouseEvent*) override;
    void mouseMoveEvent(QMouseEvent*) override;
    void mouseReleaseEvent(QMouseEvent*) override;
    void leaveEvent(QEvent*) override;
    bool eventFilter(QObject* o, QEvent* e) override;

private:
    WindowFrame(FrameRegistry* registry, QWidget* content, QmlView* title, int border, int titleHeight);
    int edgesAt(const QPoint& pos) const;
    void updateCursor(int edges);
    QVariantMap data() const;

    std::function<QSize(const QSize&)> constrain_;
    FrameRegistry* reg_;
    QmlView* title_;
    QPointer<FrameWindow> sub_;
    int border_;
    int titleHeight_;
    int edges_ = 0;           // the resize in progress (Qt::Edges bits), 0 = none
    QPoint pressGlobal_;
    QRect pressGeometry_;
};
