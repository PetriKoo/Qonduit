#pragma once

#include <QList>
#include <QPointer>
#include <QWidget>

class Desktop;
class FrameRegistry;

/// A window's frame: a top-level X window of its own (not an MDI subwindow), so a compositor (picom) sees each window separately (shadows, rounding, fading).
/// The window bypasses the window manager (X11BypassWindowManagerHint; Qonduit is the window manager itself) and is stacked with raise().
///
/// The position (`pos`, `x`, `y`, `geometry`, `move`, `setGeometry`) is in the desktop viewport's coordinates as with an MDI subwindow, so
/// the window management and frame code stays as it was; the screen coordinates come from QWidget::pos() etc.
class FrameWindow : public QWidget {
    Q_OBJECT
public:
    explicit FrameWindow(FrameRegistry* registry);

    /// The frame's content (a WindowFrame or the content as it is).
    void setContent(QWidget* content);
    QWidget* widget() const { return content_; }

    // --- viewport coordinates ---
    QPoint pos() const { return QWidget::pos() - origin(); }
    int x() const { return pos().x(); }
    int y() const { return pos().y(); }
    QRect geometry() const { return QRect(pos(), size()); }
    void move(const QPoint& p) { QWidget::move(p + origin()); }
    void move(int x, int y) { move(QPoint(x, y)); }
    void setGeometry(const QRect& r) { QWidget::setGeometry(QRect(r.topLeft() + origin(), r.size())); }
    void setGeometry(int x, int y, int w, int h) { setGeometry(QRect(x, y, w, h)); }

    /// The window's title belongs to the frame (taskbar, title bar); the X window's name stays fixed, so tools (xdotool, wmctrl)
    /// do not confuse the frame with the program's own window.
    QString windowTitle() const { return title_; }
    void setWindowTitle(const QString& title);

    // --- state ---
    bool isMinimized() const { return minimized_; }
    bool isMaximized() const { return false; }   // maximizing belongs to the frame (zoomSub, pk_zoomed), not an X state
    void showMinimized();
    void showNormal();
    /// The window is active right now (keyboard focus or the program's window).
    bool isActiveFrame() const;

signals:
    /// Minimized or restored (the counterpart of the MDI subwindow's signal).
    void windowStateChanged(Qt::WindowStates oldState, Qt::WindowStates newState);

protected:
    void showEvent(QShowEvent*) override;
    void hideEvent(QHideEvent*) override;

private:
    QPoint origin() const;

    FrameRegistry* reg_;
    QWidget* content_ = nullptr;
    bool minimized_ = false;
    QString title_;
};

/// The list of windows and the active window (the counterpart of the MDI area's activation history): the taskbar, window management and the frames use this.
class FrameRegistry : public QObject {
    Q_OBJECT
public:
    FrameRegistry(Desktop* desktop, QObject* parent = nullptr);

    Desktop* desktop() const { return desktop_; }
    QWidget* viewport() const;
    /// All windows in creation order.
    QList<FrameWindow*> frames() const;
    FrameWindow* active() const { return active_; }
    /// Activates a window and brings it to the front (null = none active). Window management sets a program's (X client's) focus by the signal;
    /// for Qonduit's own window the focus is given here.
    void activate(FrameWindow* frame);
    /// "Always on top" (property pk_above): raises these windows above the ordinary windows (`top` last = topmost, if it is one of them).
    void raiseAbove(FrameWindow* top = nullptr);
    /// The window's menu was requested (a right click on the title bar or the taskbar button): the window and the menu's position (global).
    void requestMenu(FrameWindow* frame, const QPoint& globalPos) { emit menuRequested(frame, globalPos); }

    // called by FrameWindow
    void add(FrameWindow* frame);
    void noteHidden(FrameWindow* frame);

signals:
    /// The active window changed (null = none).
    void activated(FrameWindow* frame);
    /// Windows were added or went away.
    void listChanged();
    /// A window was raised to the front (the taskbar is raised above it).
    void raised();
    void menuRequested(FrameWindow* frame, const QPoint& globalPos);

private:
    void remove(FrameWindow* frame);
    void activateNext();

    Desktop* desktop_;
    QList<QPointer<FrameWindow>> frames_;
    QList<QPointer<FrameWindow>> mru_;   // the most recently active first
    QPointer<FrameWindow> active_;
    int nextSeq_ = 0;
};
