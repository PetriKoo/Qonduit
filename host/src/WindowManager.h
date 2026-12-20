#pragma once

#include <QHash>
#include <QJsonArray>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QMap>
#include <QMargins>
#include <QSize>
#include <QPointer>
#include <QStringList>
#include <QString>
#include <QImage>
#include <QSet>
#include <xcb/xcb.h>

class FrameWindow;
class QSocketNotifier;
class QWidget;
class Shell;

/// X11 window manager: Qonduit takes over other programs' windows and shows them as desktop windows
/// (frame, title, dragging, resizing, taskbar). Mechanism only: the rules (placement, the frames' look,
/// shortcuts) come from modules. Wayland sessions are not supported.
/// WM_NORMAL_HINTS: size, step and aspect ratio limits (the client area's size).
struct SizeHints {
    QSize minSize, maxSize, base, inc;
    bool userPos = false, progPos = false;   // USPosition / PPosition: the program or the user has set the window's position
    int minAspectNum = 0, minAspectDen = 0, maxAspectNum = 0, maxAspectDen = 0;
    /// Clamps a size to the limits: aspect ratio, then the increments (rounding down, not below the minimum) and finally the limits.
    QSize constrain(QSize s) const;
    /// Only the minimum and maximum size (the rules and the module's commands decide: steps and aspect ratio apply only when the user drags the frame).
    QSize clamp(QSize s) const {
        if (minSize.isValid()) s = s.expandedTo(minSize);
        if (maxSize.isValid()) s = s.boundedTo(maxSize);
        return s;
    }
    bool any() const { return minSize.isValid() || maxSize.isValid() || inc.isValid() || maxAspectDen > 0 || minAspectDen > 0; }
};

class WindowManager : public QObject {
    Q_OBJECT
public:
    explicit WindowManager(Shell* shell, QObject* parent = nullptr);
    ~WindowManager() override;

    /// Becomes the window manager. Returns false (and the reason) if the environment is not X11 or another manager is running.
    bool start(QString* reason);
    bool active() const { return conn_ != nullptr; }

    /// The module's window rules (protocol 12.3). One layer per owner: newest first, in order within a layer;
    /// each property is set by the first matching rule that sets it. An invalid list is rejected as a whole.
    bool setRules(QObject* owner, const QJsonArray& rules, QString* error);
    void removeRules(QObject* owner);

    /// The managed windows (described as `wm_window_added` events) and the commands (protocol 12.2).
    QJsonArray windows() const;
    /// The desktop area (the windows' coordinate system): the wm_area event.
    QJsonObject area() const { return areaEvent(); }
    bool moveResize(quint32 xid, const QJsonObject& geometry, QString* error);
    bool setState(quint32 xid, const QString& state, QString* error);
    bool activateWindow(quint32 xid);
    bool closeWindow(quint32 xid);

    /// Shortcuts (protocol 12.6): one layer per owner, newest first. Returns false (and an error) if the list is invalid;
    /// `failed` gets the ids of the entries whose key combination is already used by another program.
    bool setKeys(QObject* owner, const QJsonArray& keys, QString* error, QStringList* failed);
    void removeKeys(QObject* owner);

    /// Workspaces (protocol 12.7).
    bool setWorkspaces(int count, const QStringList& names, QString* error);
    bool switchWorkspace(int index);
    bool moveToWorkspace(quint32 xid, int workspace, QString* error);
    /// The managed window's X id from its frame (0 if the frame is not another program's window) and the window's workspace (-1 = all, -2 = not managed).
    quint32 xidOf(FrameWindow* sub) const;
    int currentWorkspace() const { return wsCurrent_; }
    /// "Always on top" changed (Shell::setWindowAbove): updates _NET_WM_STATE and tells the subscribers.
    void noteAbove(FrameWindow* sub, bool on);
    /// Forced close: cuts the program's X connection (XKillClient) and ends its process (SIGKILL) if it is still alive; an error if the window is not found.
    bool killWindow(quint32 xid, QString* error);
    int workspaceOf(quint32 xid) const;
    QJsonObject workspaceEvent() const;

    /// The edges reserved by docks (_NET_WM_STRUT[_PARTIAL]): the desktop and the taskbar keep clear of them.
    QMargins struts() const { return struts_; }

    /// The notification area (XEmbed, _NET_SYSTEM_TRAY_S0): accepts icon windows and embeds them into the host's widgets. Returns false if another tray manager already exists.
    bool startTray();
    bool trayActive() const { return trayMgr_ != 0; }
    /// Embeds an icon (an X window id) into the given native parent (`parentWinId`) at `size`×`size`.
    void embedTrayIcon(quint32 icon, quint32 parentWinId, int size);
    /// Releases the icon back to the root (before the embedding widget is destroyed).
    void releaseTrayIcon(quint32 icon);
    QString trayIconTitle(quint32 icon) const;
    /// The icon has an alpha channel (a 32-bit ARGB window): its content is fetched with the Composite/Damage extensions and drawn into the host's widget respecting the alpha.
    bool trayIconIsArgb(quint32 icon) const { return argbIcons_.contains(icon); }

    // --- testing ---
    QJsonArray debugWindows() const;
    bool debugClose(quint32 xid);
    bool debugActivate(quint32 xid);

signals:
    /// A shortcut was pressed: the owner and the entry's id.
    void keyPressed(QObject* owner, const QString& id);
    /// A window event for the subscribers: wm_window_added / removed / changed / activated / state.
    void wmEvent(const QJsonObject& event);
    /// An XEmbed icon asked to be docked / disappeared.
    void trayIconDocked(quint32 icon);
    void trayIconGone(quint32 icon);
    /// New content of an ARGB icon (after a Damage event).
    void trayIconImage(quint32 icon, const QImage& image);

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    struct Rule {
        QString cls, titleContains, type;   // conditions (empty = no condition)
        QString place, state;                // empty = not set
        bool hasPos = false;
        int x = 0, y = 0;
        int width = -1, height = -1;         // -1 = not set
        int decorated = -1, taskbar = -1;    // -1 = not set
        int workspace = -2;                  // -2 = not set, -1 = all workspaces
    };
    struct Layer {
        QObject* owner;
        QList<Rule> rules;
    };
    struct Effective {
        QString place, state;
        bool hasPos = false;
        int x = 0, y = 0, width = -1, height = -1;
        bool decorated = true, taskbar = true;
        int workspace = -2;
    };
    struct KeyBinding {
        QString id;
        uint16_t mods = 0;
        uint32_t sym = 0;
        QList<xcb_keycode_t> codes;
    };
    struct KeyLayer {
        QObject* owner;
        QList<KeyBinding> binds;
    };

    struct Managed {
        xcb_window_t win = 0;
        QString wmInstance;
        QString type = "normal";   // normal | dialog
        int workspace = 0;         // -1 = on all workspaces
        bool wsHidden = false;     // hidden, because the window is on another workspace
        QString hiddenState = "normal";
        QString lastState = "normal";
        QPointer<FrameWindow> sub;
        QPointer<QWidget> container;
        QString title;
        QString wmClass;
        bool deleteSupported = false;
        bool takeFocus = false;
        bool grabbed = false;
        bool closing = false;
        bool fullscreen = false;     // _NET_WM_STATE_FULLSCREEN: fills the whole screen (taskbar hidden)
        SizeHints hints;             // WM_NORMAL_HINTS (the client area's size)
        uint32_t extents[4] = {0, 0, 0, 0};   // the last published _NET_FRAME_EXTENTS
        bool extentsSet = false;
        qint64 managedAtMs = 0;           // the moment it was taken under management (size tracking waits for the layout to finish)
    };

    void drain();
    void releaseAll();
    bool releasing_ = false;
    void handle(xcb_generic_event_t* ev);
    void onMapRequest(xcb_window_t win);
    void onSyntheticUnmap(xcb_window_t win);
    void onConfigureRequest(xcb_configure_request_event_t* ev);
    void onProperty(xcb_window_t win, xcb_atom_t atom);
    void onClientMessage(xcb_client_message_event_t* ev);
    void onButtonPress(xcb_window_t win, xcb_timestamp_t time);

    void manage(xcb_window_t win);
    void unmanage(xcb_window_t win, bool alive);
    void requestClose(xcb_window_t win);
    void activate(xcb_window_t win);
    void subActivated(FrameWindow* sub);
    void setFocus(xcb_window_t win);
    void grabButtons(Managed& m, bool grab);
    void publishClientList();
    void adoptExisting();
    void sendConfigureNotify(const Managed& m);
    void kickRepaint(xcb_window_t win);
    void forceRepaintIfBlack(xcb_window_t win);
    void shapeFromAlpha(xcb_window_t win);
    void fitClient(xcb_window_t win, const QSize& want);
    void scheduleClientSizeCheck(xcb_window_t win);
    void scheduleConfigureNotify(xcb_window_t win);
    void publishFrameExtents(const Managed& m);
    // Temporary debugging log (WmTrace.h): the conversation between window management and programs
    void traceEvent(xcb_generic_event_t* ev);
    void traceState(xcb_window_t win, const char* when);
    void dumpBlankJava(xcb_window_t win);
    QString atomName(xcb_atom_t atom);
    QString winLabel(xcb_window_t win);
    QHash<xcb_atom_t, QString> atomNames_;
    uint32_t lastExtents_[4] = {4, 4, 34, 4};   // the last published frame edges: the answer to _NET_REQUEST_FRAME_EXTENTS before the window has been taken under management
    std::set<xcb_window_t> pendingConfigure_;
    std::set<xcb_window_t> pendingSizeCheck_;
    Effective effective(const Managed& m) const;
    QJsonObject describe(const Managed& m) const;
    QRect areaRect() const;
    QJsonObject areaEvent() const;
    QPoint clientOffset(const Managed& m) const;
    void watchState(const Managed& m);
    void applyWorkspace(Managed& m);
    void onKeyPress(uint8_t code, uint16_t state);
    void regrabKeys(const QObject* reportFor, QStringList* failed);
    QList<xcb_keycode_t> keycodesFor(uint32_t sym);
    void publishWorkspaces();
    QString stateOf(const Managed& m) const;

    xcb_atom_t atom(const char* name);
    QByteArray property(xcb_window_t win, xcb_atom_t prop, xcb_atom_t type, uint32_t longs = 1024) const;
    QString readTitle(xcb_window_t win) const;
    QList<xcb_atom_t> atomList(xcb_window_t win, xcb_atom_t prop) const;
    bool isOwn(xcb_window_t win) const;
    Managed* find(xcb_window_t win);
    Managed* findBySub(FrameWindow* sub);

    Shell* shell_;
    xcb_connection_t* conn_ = nullptr;
    xcb_window_t root_ = 0;
    xcb_window_t check_ = 0;
    QSocketNotifier* notifier_ = nullptr;
    QHash<xcb_window_t, Managed> managed_;
    QList<Layer> layers_;
    QList<KeyLayer> keyLayers_;
    int wsCount_ = 1;
    int wsCurrent_ = 0;
    QStringList wsNames_;
    QMap<int, xcb_window_t> wsLastActive_;
    xcb_window_t lastActive_ = 0;
    QList<xcb_window_t> order_;   // _NET_CLIENT_LIST: the order in which windows were taken under management

    struct Atoms {
        xcb_atom_t protocols, deleteWindow, takeFocus, wmState, netWmName, utf8, netWmPid, supported, supportingCheck,
            clientList, activeWindow, closeWindow, numberOfDesktops, currentDesktop, windowType, typeDock, typeDesktop,
            wmChangeState, typeDialog, typeSplash, typeNotification, netWmDesktop, strutPartial, strut, workarea, traySel, trayOpcode, manager, xembed, xembedInfo, trayOrientation, netWmState, stateAbove, stateFullscreen, stateDemands, stateMaxVert, stateMaxHorz, frameExtents, requestFrameExtents;
    } a_{};
    void setUrgent(Managed& m, bool on);
    void updateStruts();
    void setupComposite();
    void grabIconImage(xcb_window_t icon);
    bool compositeOk_ = false;
    QSet<xcb_window_t> argbIcons_;
    QHash<xcb_window_t, uint32_t> damages_;
    uint8_t damageBase_ = 0;
    uint32_t argbVisual_ = 0;
    void setFullscreen(Managed& m, bool on);
    void updateFullscreenMode();
    void publishNetState(const Managed& m);
    /// Reads the WM_NORMAL_HINTS limits; returns true if the property has a minimum or maximum size (Qt rewrites an embedded window's hints itself without them).
    bool readHints(xcb_window_t win, SizeHints* hints) const;
    void applyHints(Managed& m);
    QList<xcb_window_t> docks_;
    QMargins struts_;
    xcb_window_t trayMgr_ = 0;
    QList<xcb_window_t> trayIcons_;
};
