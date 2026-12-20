#pragma once

#include "Menus.h"

#include <QFont>
#include <QHash>
#include <QJsonArray>
#include <QIcon>
#include <QJsonObject>
#include <QMdiArea>
#include <QPixmap>
#include <QPointer>
#include <QString>
#include <QVariantAnimation>
#include <QVariantList>
#include <QVariantMap>
#include <functional>
#include <QWidget>

class ClientConnection;
class ScreenWidget;
class ObjectDesktop;
class WindowManager;
class QmlView;
class TrayHost;
class QHBoxLayout;
class QLabel;
class FrameWindow;
class FrameRegistry;
class QPushButton;
class QTimer;

/// The area of one display on the desktop (viewport coordinates): `rect` the whole display, `work` the work area (on the primary display without the taskbar).
struct DesktopArea {
    QString name;
    QRect rect;
    QRect work;
    bool primary = false;
};

/// The desktop: an MDI area with a wallpaper behind it (a dark gradient and colored glows). With several displays each display has its own wallpaper
/// and its own icon pane: on the primary display the root pane (`setBackdrop`), on the others a container chosen by the module (`setMonitorPane`).
class Desktop : public QMdiArea {
    Q_OBJECT
public:
    explicit Desktop(QWidget* parent = nullptr);

signals:
    void areaResized();

public:
    /// The displays' areas (empty = one display, the whole viewport). Updates the wallpapers and icon panes.
    void setAreas(const QList<DesktopArea>& areas);
    const QList<DesktopArea>& areas() const { return areas_; }
    /// A display's own icon pane (not for the primary display); null removes it.
    void setMonitorPane(const QString& monitorName, QWidget* pane);

    /// A transparent background element (the desktop's icon pane) that stays below the windows.
    void setBackdrop(QWidget* widget);
    /// The module's QML draws the wallpaper (target wallpaper): a gradient with glows or an image by the theme; without it the host draws it itself.
    void applyWallpaperQml();
    QmlView* wallpaperView() const { return walls_.isEmpty() ? nullptr : walls_.first(); }

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

private:
    QHash<QSize, QPixmap> caches_;
    QWidget* backdrop_ = nullptr;
    QList<DesktopArea> areas_;
    QHash<QString, QPointer<QWidget>> monitorPanes_;
    QList<QmlView*> walls_;   // one wallpaper view per display
    QString wallSource_;
    void pushWallpaper();
    void layoutAreas();
    void dropWalls();
};

/// The wallpaper (a dark gradient and colored glows) at the given size.
QPixmap makeWallpaper(const QSize& size);

/// The splash screen: a logo on a black background fades in and out. A click or a key skips it.
class Splash : public QWidget {
    Q_OBJECT
public:
    Splash(const QPixmap& image, int fadeInMs, int holdMs, int fadeOutMs, QWidget* parent);
    void start();

signals:
    void finished();

protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void keyPressEvent(QKeyEvent* event) override;

private:
    void finish();

    QPixmap image_;
    QVariantAnimation anim_;
    qreal opacity_ = 0;
    bool done_ = false;
};

/// The taskbar: the start menu, the open windows, the notification area and the clock.
class TaskBar : public QWidget {
    Q_OBJECT
public:
    TaskBar(Desktop* desktop, FrameRegistry* frames, const QString& socketPath, const QPixmap& mark, const QString& specDir, QWidget* parent = nullptr);

    void notify(const QString& text);
    void scheduleRebuild();
    /// Loads the start menu's QML into memory in advance (invisible, outside the screen).
    void prewarmStartMenu();
    /// Workspaces: buttons in the taskbar (hidden when there is only one workspace).
    void setWorkspaces(int count, int current, const QStringList& names);
    QJsonObject debugInfo() const;

    /// A part of the start menu defined by a module (replaces the same owner's earlier one). An empty list removes the part.
    void setStartMenu(QObject* owner, const QList<MenuEntry>& entries);
    void removeStartMenu(QObject* owner);
    QJsonArray startMenuJson() const;
    /// Testing: "taskbar" (the bar's QML view) or "startmenu" (the open start menu); null if there is no such target.
    bool debugTriggerStart(const QString& id);
    /// Testing: a right click on the taskbar's row `row` (from 0; the QML bar and the fallback bar); false if there is no such row.
    bool debugTaskMenu(int row);
    QmlView* debugQml(const QString& which) const;
    /// The ShellQml store's `taskbar` target changed: the QML bar is created, reloaded or removed.
    void syncQml();
    /// A full-screen window: the bar is hidden regardless of the theme's flag.
    void setHiddenForFullscreen(bool on);
    /// The notification area's icons for the QML bar (TrayHost::model).
    void setTray(const QVariantList& model);
    /// An XEmbed icon: returns the widget the window is embedded into; the QML gives the position (setEmbedGeometry).
    QWidget* addEmbed(quint32 icon, const QString& title, bool argb = false);
    /// New content of an ARGB icon (Composite/Damage): the widget draws it against the bar's background, respecting the alpha.
    void setEmbedImage(quint32 icon, const QImage& image);
    QWidget* embedWidget(quint32 icon) const { return embeds_.value(icon); }
    void removeEmbed(quint32 icon);
    void setEmbedGeometry(quint32 icon, const QRect& rect);

signals:
    void trayRequested(int id, const QString& button, const QPoint& globalPos, int delta);
    void workspaceRequested(int index);
    void shutdownRequested();
    void startMenuTriggered(QObject* owner, const QString& id);
    /// A right click (or a context menu request) on a window button: the window and the menu's position (global).
    void taskMenuRequested(FrameWindow* sub, const QPoint& globalPos);
    /// An unknown event from the QML bar (the host does not handle it itself): goes to the module.
    void qmlEventForwarded(const QString& name, const QJsonValue& value);

private:
    void rebuild();
    void toggle(FrameWindow* sub);
    void showStartMenu();
    void applyTheme();
    void updateClock();
    void activateStart(QObject* owner, const MenuEntry& entry);
    void pushData();
    void pushTasks();
    void pushWorkspaces();
    QVariantList startModel(QList<std::function<void()>>* actions);
    void showQmlStartMenu(int buttonX, bool warmup = false);
    void showWidgetStartMenu();

    struct Section {
        QPointer<QObject> owner;
        QList<MenuEntry> entries;
    };
    QList<Section> startSections_;

    Desktop* desktop_;
    FrameRegistry* frames_;
    QString socketPath_;
    QPushButton* start_;
    QWidget* tasks_;
    QWidget* ws_;
    QHBoxLayout* wsLayout_;
    int wsCount_ = 1;
    QHBoxLayout* tasksLayout_;
    QLabel* notice_;
    QLabel* clock_;
    QTimer* rebuildTimer_;
    QTimer* noticeTimer_;

    // The QML taskbar (spec/qml/taskbar.qml); without it the widgets above are used
    QmlView* qml_ = nullptr;
    QPointer<QmlView> startPopup_;
    QList<QPointer<FrameWindow>> taskSubs_;
    QString noticeText_;
    QString specDir_;
    QString markUrl_;
    QWidget* trayBox_ = nullptr;   // the fallback bar's notification area (StatusNotifier icons as buttons)
    void rebuildTrayButtons();
    QHash<quint32, QPointer<QWidget>> embeds_;
    QHash<quint32, QString> embedTitles_;
    void pushTray();
    QVariantList trayModel_;
    int trayNonce_ = 0;
    int tasksNonce_ = 0;
    int wsNonce_ = 0;
    int wsCurrent_ = 0;
    QStringList wsNames_;
    QString qmlSource_;
    bool fsHidden_ = false;
};

/// The full-screen shell: the desktop, the taskbar and the splash screen.
class Shell : public QWidget {
    Q_OBJECT
public:
    Shell(const QString& socketPath, const QString& specDir, const QString& cacheDir, bool showSplash, QWidget* parent = nullptr);

    ObjectDesktop* objects() const { return objects_; }
    Desktop* desktop() const { return desktop_; }
    /// The list of windows and the active window.
    FrameRegistry* frames() const { return frames_; }
    /// The window manager (null if not in use); the caller keeps the ownership.
    WindowManager* windowManager() const { return wm_; }
    void setWindowManager(WindowManager* wm);
    /// Displays: with several displays each has its own desktop (wallpaper and icon pane) and the taskbar is only on the primary display. Called when the displays or the primary display change.
    void applyMonitors();
    /// Preloading at startup: creates things that take a second when cold (the window frame, the start menu), so even the first
    /// window or menu opens fast. Programs (e.g. Java) stop waiting for a slow frame. Add new preloaded things here.
    void prewarm();
    /// Spans the shell over all displays (full screen without the `--windowed` option).
    void setSpanMonitors(bool on) { spanMonitors_ = on; }
    /// The primary display's work area in the shell's global coordinates (without the taskbar): the windows' default place, the center of dialogs.
    QRect primaryWorkRect() const;
    bool multiMonitor() const { return multi_; }
    /// The center of dialogs (global): the middle of the primary display's work area if `parent` belongs to the shell; otherwise the middle of `parent`.
    static QPoint dialogCenter(QWidget* parent);
    /// The `monitors` event for modules: the displays (name, x, y, width, height, primary) and the primary display's name.
    QJsonObject monitorsEvent() const;
    /// The edges reserved by docks (strut): the shell's content keeps clear of them.
    void setScreenMargins(const QMargins& m);
    /// A full-screen window active: the taskbar is hidden and the docks' edge reservations are ignored.
    void setFullscreenMode(bool on);
    bool fullscreenMode() const { return fullscreenMode_; }

    /// Adds a window to the desktop and returns it.
    /// `decorated` false = no frame and no title bar; `taskbar` false = no button in the taskbar.
    FrameWindow* addWindow(QWidget* content, const QString& title, const QSize& size, bool decorated = true, bool taskbar = true, bool foreign = false, bool activate = true, bool show = true);
    void notify(const QString& text);
    void refreshTaskbar() { taskBar_->scheduleRebuild(); }
    void setWorkspaces(int count, int current, const QStringList& names) { taskBar_->setWorkspaces(count, current, names); }

    /// Starts the splash screen (called when the shell has been shown).
    void start();

    /// Shutdown has been decided: closing the window (QApplication::quit) no longer asks for confirmation.
    void allowClose() { quitting_ = true; emit closingDown(); }

    /// Adds a full-screen view on top of the shell (the splash screen stays on top of it until it fades).
    void addScreen(ScreenWidget* screen);
    /// Shuts down at once without confirmation (the module's request `request_shutdown` without a `confirm` value).
    void shutdownNow();
    void clientGone(ClientConnection* client);

    // --- The taskbar's window menu (protocol 14): a right click on a window button ---
    /// A module subscribes to (or cancels) `task_menu_request` events: the newest subscriber gets the request and decides the menu's contents. Without a subscriber the host shows its own minimal menu.
    void subscribeTaskMenu(ClientConnection* client, bool on);
    /// Shows the menu defined by the module (`popup_menu`); without a position (global), the last request's position. The choice comes back as a `menu_action` event.
    bool popupTaskMenu(ClientConnection* client, int taskId, const QList<MenuEntry>& items, const QPoint* pos, QString* code, QString* error);
    /// Runs a window command (`task_command`): activate, close, kill, minimize, restore, maximize, snap_left, snap_right, to_workspace, sticky, above, move_by, resize_by.
    /// `args` are the message's other fields (workspace, on, dx, dy, dw, dh).
    bool runTaskCommand(int taskId, const QString& command, const QJsonObject& args, QString* code, QString* error);
    /// "Always on top": brings the window above the ordinary ones and keeps it there. For a program's window also updates _NET_WM_STATE.
    void setWindowAbove(FrameWindow* sub, bool on);
    bool debugTaskMenu(int row) { return taskBar_->debugTaskMenu(row); }

    // --- testing ---
    /// The state and control of the shutdown confirmation: action = "" (state only), "yes", "no", "escape" or "enter".
    QJsonObject debugShutdown(const QString& action);
    QJsonObject debugUi() const;
    /// Testing: the "taskbar" or "startmenu" QML view (null if there is none).
    QmlView* debugQml(const QString& which) const;
    QmlView* debugFrame(const QString& which) const;
    /// The notification area: starts the StatusNotifier host (session bus); does nothing if there is no bus.
    void startTray();
    QJsonObject debugTray() const;
    void debugTrayClick(int id, const QString& button, int delta);
    void setStartMenu(ClientConnection* client, const QList<MenuEntry>& entries);
    QJsonArray debugStartMenu() const;
    bool debugTriggerStart(const QString& id);

signals:
    /// The taskbar's QML sent an event the host does not handle itself: passed on to the module that set the QML (`shell_qml_event`).
    void shellQmlEvent(const QString& target, const QString& name, const QJsonValue& value);
    void monitorsChanged();
    void shutdownConfirmed();
    void workspaceRequested(int index);
    /// Shutdown begins: window management releases the programs' windows before the frames are closed.
    void closingDown();

public slots:
    void requestShutdown();

protected:
    void closeEvent(QCloseEvent* event) override;
    bool eventFilter(QObject* watched, QEvent* event) override;
    void showEvent(QShowEvent* event) override;
    void moveEvent(QMoveEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

private:
    void applyFont();
    void applyAppStyle();
    void relayoutMonitors();
    void layoutScreens();
    /// The taskbar's window to the right place (at the reserved space or the primary display's bottom edge) and above the frames.
    void syncTaskbar();
    void raiseTaskbar();
    QRect primaryLocalRect() const;
    QWidget* curtain_ = nullptr;   // a black cover over the other displays while the splash or full-screen view is shown (the content is centered on the primary display)
    bool multi_ = false;
    bool spanMonitors_ = false;

    Desktop* desktop_;
    FrameRegistry* frames_;
    QWidget* taskWin_ = nullptr;      // the taskbar's own top-level window: stays above the window frames
    QWidget* taskSpacer_ = nullptr;   // reserves the taskbar's place in the shell's layout (one display)
    TaskBar* taskBar_;
    Splash* splash_ = nullptr;
    ObjectDesktop* objects_ = nullptr;
    WindowManager* wm_ = nullptr;
    QIcon icon_;
    QPixmap mark_;
    QFont baseFont_;
    bool quitting_ = false;
    QMargins margins_;
    bool fullscreenMode_ = false;
    TrayHost* tray_ = nullptr;
    bool trayEnabled_ = false;
    QString specDir_;
    QPointer<QWidget> shutdownDialog_;   // the open shutdown confirmation (QML)
    QPointer<FrameWindow> focusBeforeScreen_;   // the window active when the full-screen view opened: gets the focus back when the view closes
    QList<QPointer<QObject>> taskMenuSubs_;   // task_menu_request subscribers (ClientConnection), newest last
    QPoint lastTaskMenuPos_;
    FrameWindow* taskById(int id) const;
    void onTaskMenuRequested(FrameWindow* sub, const QPoint& globalPos);
    void showDefaultTaskMenu(FrameWindow* sub, const QPoint& globalPos);
};
