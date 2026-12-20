#pragma once

#include "Menus.h"

#include <QHash>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QPixmap>
#include <QPoint>
#include <QPointer>
#include <QString>
#include <QStringList>
#include <QVariantMap>
#include <QJsonValue>

#include <functional>
#include <optional>

class ClientConnection;
class QmlView;
class QDialog;
class ContainerView;
class ItemPane;
class FrameWindow;
class QTimer;
class QWidget;
class Shell;

/// An object type defined by a module (protocol.md chapter 7.2).
struct TypeDef {
    QString id;
    QString label;
    QString icon;
    bool container = false;
    bool creatable = false;
    bool acceptsFiles = false;   // files can be dropped on the icon from a file manager (item_files_dropped)
    QStringList accepts;   // empty = all
    bool hasMenu = false;               // the module has defined the icon's menu (otherwise the default: Open, Delete)
    QList<MenuEntry> menu;              // the icon's menu
    QList<MenuEntry> backgroundMenu;    // the container's own entries for an empty spot (container types)
};

/// One object on the desktop. `key` is the host's internal unique identifier ("<client>:<id>").
struct SceneItem {
    QString key;
    QString id;           // the module's own identifier
    QString parentKey;    // Scene::rootKey() or the container's key
    QString type;
    QString name;
    QString status;
    qint64 seq = 0;       // the place in the parent's order (invalidates old order entries on move and removal)
    QString tooltip;      // tooltip text (empty = "type: name")
    QString icon;         // the object's own icon (defined by the module or a file name); empty = the type's icon
    ClientConnection* owner = nullptr;
    bool hasPos = false;
    bool hidden = false;  // not shown in any pane (e.g. another display's desktop container)
    QPoint pos;
};

/// The object desktop's data model: types, objects and the containers' contents. Knows nothing about the user interface.
class Scene : public QObject {
    Q_OBJECT
public:
    static QString rootKey() { return QStringLiteral("desktop"); }
    static QString makeKey(ClientConnection* client, const QString& id);

    void defineType(ClientConnection* client, const TypeDef& def);
    const TypeDef* typeOf(ClientConnection* client, const QString& typeId) const;
    const TypeDef* typeOfItem(const SceneItem& item) const;
    QList<TypeDef> typesOf(ClientConnection* client) const;
    QList<ClientConnection*> typeOwners() const { return types_.keys(); }

    const SceneItem* find(const QString& key) const;
    const SceneItem* findById(ClientConnection* client, const QString& id) const;
    QStringList children(const QString& parentKey) const;
    int itemCount(ClientConnection* client) const;
    QList<SceneItem> itemsOf(ClientConnection* client) const;

    bool addItem(ClientConnection* client, const QString& id, const QString& parentId, const QString& type,
                 const QString& name, std::optional<QPoint> pos, QString* code, QString* error, const QString& icon = QString());
    bool removeItem(ClientConnection* client, const QString& id, QString* code, QString* error);
    bool moveItem(ClientConnection* client, const QString& id, const QString& parentId, std::optional<QPoint> pos,
                  bool changeParent, QString* code, QString* error);
    bool updateItem(ClientConnection* client, const QString& id, const QJsonObject& changes, QString* code, QString* error);
    void setTooltip(ClientConnection* client, const QString& id, const QString& text);
    void setHidden(ClientConnection* client, const QString& id, bool hidden);
    /// The order of a container's objects of its own module: the given ones first in the given order (the rest keep their order ahead of them); `autoLayout` removes fixed positions.
    bool arrange(ClientConnection* client, const QString& parentId, const QStringList& ids, bool autoLayout, QString* code, QString* error);
    void removeAllOf(ClientConnection* client);

    /// Local drop rules: the type is accepted, the same module and no cycle.
    bool accepts(const QString& containerKey, const QString& itemKey) const;
    bool isSelfOrDescendant(const QString& ancestorKey, const QString& key) const;

signals:
    void childrenChanged(const QString& parentKey);
    void itemChanged(const QString& key);
    void itemRemoved(const QString& key);

private:
    bool resolveParent(ClientConnection* client, const QString& parentId, QString* parentKey, QString* code, QString* error) const;
    void removeRecursive(const QString& key);

    QHash<QString, SceneItem> items_;
    // parent key -> the order of the children. An entry is valid only if the object still exists in the same parent with the same
    // `seq` value: removal and moving are thus O(1) and the list is cleaned lazily (children()).
    struct OrderEntry {
        QString key;
        qint64 seq;
    };
    mutable QHash<QString, QList<OrderEntry>> order_;
    QHash<ClientConnection*, int> counts_;   // the number of objects per module (itemCount without a scan)
    qint64 nextSeq_ = 1;
    QHash<ClientConnection*, QHash<QString, TypeDef>> types_;
};

/// Which type can be created from the menu in a given container.
struct Creatable {
    ClientConnection* client;
    TypeDef def;
};

/// An entry of the empty-spot menu: "New <type>…" (creation) or the module's own entry.
struct BackgroundItem {
    MenuEntry entry;
    bool create = false;
    ClientConnection* client = nullptr;
    QString typeId;   // for creation entries
};

/// One object being dropped and its position in the target.
struct DropItem {
    QString key;
    QPoint pos;
};

/// The object desktop's controller: connects the data model, the panes (icons and container windows) and the modules.
class ObjectDesktop : public QObject {
    Q_OBJECT
public:
    ObjectDesktop(Shell* shell, const QString& specDir, const QString& cacheDir, QObject* parent = nullptr);

    Scene* scene() { return &scene_; }
    ItemPane* rootPane() const { return rootPane_; }
    Shell* shell() const { return shell_; }

    // --- module commands (return false and set code/error on an error) ---
    bool defineType(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    /// The module's own icon (define_icon): the image data as base64, the name is the identifier of the types' and objects' `icon` fields.
    bool defineIcon(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    /// Where the object's icon comes from: module, file or placeholder (testing).
    QString iconSource(const SceneItem& item) const;
    bool addItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool removeItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool moveItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool updateItem(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    bool arrangeItems(ClientConnection* client, const QJsonObject& m, QString* code, QString* error);
    /// An icon size change request (Ctrl+wheel on a pane): the `icon_zoom` event for modules that have types.
    void requestZoom(int direction);
    void dropResult(ClientConnection* client, const QJsonObject& m);
    void clientGone(ClientConnection* client);

    // --- user interface requests ---
    void openItem(const QString& key);
    void requestDrop(const QString& itemKey, const QString& targetKey, const QPoint& pos, bool copy);
    /// A drop of several objects: the first is the dragged (primary) object. All must be acceptable to the target; one item_drop per owner.
    void requestDrop(const QList<DropItem>& items, const QString& targetKey, bool copy);
    void requestDelete(const QString& key);
    void requestDelete(const QStringList& keys);
    /// The clipboard shortcuts on a pane: `clipboard_request` (op copy/cut: the selected objects per owner; op paste: the container whose owner gets the request).
    void requestClipboard(const QString& op, const QStringList& keys, const QString& containerKey);
    /// Whether files can be dropped on the object's icon (the type's `accepts_files`).
    bool acceptsFiles(const QString& key) const;
    /// Whether files can be dropped from a file manager on a container's (the desktop's or a container window's) background: the container type's `accepts_files` or on the desktop the module's `desktop_options`.
    bool acceptsBackgroundFiles(const QString& containerKey) const;
    /// Files were dropped on a container's background (`background_files_dropped`).
    void sendBackgroundFilesDropped(const QString& containerKey, const QStringList& paths, const QPoint& pos);
    /// The module accepts files on the desktop background (`desktop_options`).
    void setDesktopFilesOwner(ClientConnection* client, bool on);
    bool hasDesktopFilesOwner(ClientConnection* client) const;
    /// A display gets its own desktop: the module's container (`container_id`) is shown as the display's icon pane (on the primary display the root). An empty container removes it.
    bool setMonitorDesktop(ClientConnection* client, const QString& monitor, const QString& containerId, QString* code, QString* error);
    void removeMonitorDesktops(ClientConnection* client);
    /// Files dropped from outside (a file manager) on an object: item_files_dropped to the module.
    void sendFilesDropped(const QString& key, const QStringList& paths);
    /// A rename request to the module (item_rename_request); the name changes only when the module confirms it with item_update.
    void requestRename(const QString& key, const QString& name);
    /// Opens the name editor at the icon (in the icon's pane).
    void beginRename(const QString& key);
    /// A container's pane (the desktop or an open container window), or null.
    ItemPane* paneFor(const QString& containerKey) const;
    QList<Creatable> creatableIn(const QString& containerKey) const;
    void createWithPrompt(const Creatable& what, const QString& containerKey, const QPoint& pos, QWidget* dialogParent);
    void sendCreateRequest(ClientConnection* client, const QString& parentId, const QString& type, const QString& name, const QPoint& pos);
    ItemPane* paneAt(const QPoint& globalPos) const;

    // --- menus (protocol chapter 10) ---
    QList<MenuEntry> itemMenu(const QString& itemKey) const;
    void triggerItemMenu(const QString& itemKey, const MenuEntry& entry);
    QList<BackgroundItem> backgroundItems(const QString& containerKey) const;
    void triggerBackground(const QString& containerKey, const BackgroundItem& item, const QPoint& pos, QWidget* dialogParent, bool useDialog = true);
    void setDesktopMenu(ClientConnection* client, const QList<MenuEntry>& entries);
    QString iconPaneQml() const;
    QVariantMap iconPaneData() const;
    QList<ItemPane*> allPanes() const;
    /// The open context menu as QML (testing; null if there is none).
    QmlView* contextMenuView() const { return contextMenu_; }
    /// Shows a context menu at `globalPos`: the module's QML as a popup (non-modal) or a QMenu as a fallback. A choice calls `onTriggered(ref, entry)`,
    /// where `ref` is the ordinal number of the selectable (Item) entry in a depth-first search.
    void popupMenu(const QPoint& globalPos, const QList<MenuEntry>& entries, std::function<void(int, const MenuEntry&)> onTriggered);
    QmlView* nameDialogView() const;
    /// A covering QML view on top of the shell (the drag ghost, a tooltip): transparent, the mouse goes through it. Returns null if there is no target QML or it does not load.
    /// `size` empty = the root object's size.
    QmlView* createOverlay(const QString& target, const QVariantMap& data, const QSize& size = QSize());
    /// A QML tooltip (target tooltip) at the mouse; returns false if there is no QML (then Qt's own tooltip).
    bool showTooltip(const QString& text, const QPoint& globalPos);
    void hideTooltip();
    /// The drag ghost (target dragghost): icon, name and count; null if there is no QML.
    QmlView* createGhost(const QString& iconUrl, const QString& name, int count, const QSize& size);
    QmlView* ghostView() const { return ghostView_; }
    QmlView* tooltipView() const { return tooltipView_; }
    /// Testing: the QML view of a container window's status bar (null if the window is not open or the status bar is the fallback).
    QmlView* statusView(const QString& containerKey) const;
    QString renameQml() const;
    QVariantMap renameData() const;
    /// Testing: the open name editor as a QML view.
    QmlView* renameView() const;
    QPixmap iconPixmap(const SceneItem& item, bool onDark);
    /// The object's icon as a PNG data URL (for QML views); cached.
    QString iconDataUrl(const SceneItem& item, bool onDark);
    void notify(const QString& text);

    // --- testing ---
    QJsonObject debugScene() const;
    QStringList openContainers() const;

private:
    void closeWindowOf(const QString& key);
    QString idForTarget(const QString& key) const;
    QPixmap loadIcon(const QString& name, const QImage& custom, bool onDark, const QString& fallbackLetter);
    QImage customIcon(ClientConnection* owner, const QString& name) const;
    QString resolveIcon(const SceneItem& item, QString* name) const;
    struct CustomIcons {
        QHash<QString, QImage> images;
        qint64 bytes = 0;
    };
    QHash<ClientConnection*, CustomIcons> customIcons_;

    Shell* shell_;
    QString specDir_;
    QString cacheDir_;
    Scene scene_;
    ItemPane* rootPane_;
    QHash<QString, QPointer<FrameWindow>> windows_;
    struct MonitorDesktop {
        ClientConnection* owner = nullptr;
        QString containerKey;
        QPointer<ItemPane> pane;
    };
    QHash<QString, MonitorDesktop> monitorDesktops_;   // display name -> desktop
    struct Pending {
        QString itemKey;
        QPointer<QTimer> timer;
    };
    QHash<int, Pending> pending_;
    int nextDrop_ = 1;
    QHash<QString, QPixmap> iconCache_;
    QList<QPair<ClientConnection*, QList<MenuEntry>>> desktopMenus_;

    QPointer<QmlView> contextMenu_;
    QPointer<ClientConnection> desktopFilesOwner_;
    QPointer<QmlView> ghostView_;
    QPointer<QmlView> tooltipView_;
    QPointer<QDialog> nameDialog_;
};
