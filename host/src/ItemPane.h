#pragma once

#include <QHash>
#include <QPixmap>
#include <QPoint>
#include <QPointer>
#include <QRect>
#include <QSet>
#include <QStringList>
#include <QString>
#include <QVector>
#include <QWidget>

class IconWidget;
class ObjectDesktop;
class QmlView;
class QLabel;
class QLineEdit;
class QScrollBar;
class QTimer;

/// Shows the contents of one container (or the desktop) as icons. The icons can be at a fixed position
/// or in automatic layout. Drag and drop: protocol.md chapter 7.4.
class ItemPane : public QWidget {
    Q_OBJECT
public:
    enum class DropState { None, Accept, Deny };

    ItemPane(ObjectDesktop* desktop, const QString& containerKey, bool onDark, QWidget* parent);

    const QString& containerKey() const { return containerKey_; }
    bool onDark() const { return onDark_; }
    ObjectDesktop* objects() const { return desktop_; }

    void setDropState(DropState state);
    // --- selection (several objects: Ctrl/Shift+click, dragging from an empty spot, Ctrl+A) ---
    void select(const QString& key);              // only this one
    void toggleSelect(const QString& key);
    void clearSelection();
    void selectAll();
    void setSelection(const QStringList& keys);
    void selectInRect(const QRect& rect, bool additive);
    bool isSelected(const QString& key) const { return selection_.contains(key); }
    /// The selected keys in the pane's order.
    QStringList selection() const;
    /// Whether all the selected ones (and `primary`) are acceptable to the target.
    bool selectionAccepted(const QString& targetKey, const QString& primary) const;
    /// Drops the selection (or only `primary` if it is not in the selection) into the target; `pos` is the primary object's position in the target.
    void dropSelection(const QString& primary, const QString& targetKey, const QPoint& pos, bool copy);
    void setDragActive(bool active);
    bool dragActive() const { return dragActive_; }
    void deleteSelection(const QString& fallback);
    void openSelection(const QString& fallback);
    /// Renaming at the icon: Enter and losing the focus confirm, Esc cancels. The editor is the module's QML (rename.qml) or a QLineEdit as a fallback; returns the editor (testing).
    QWidget* beginRename(const QString& key);
    /// Testing: the name editor as a QML view (null if the editor is a QLineEdit or there is none).
    QmlView* renameView() const;
    /// The key whose name is being edited right now (empty if none).
    QString renamingKey() const;
    /// The module's QML (target iconpane) draws the icons, the selection, the selection band and the drop highlight; the icons' widgets are then a transparent input layer.
    bool qmlActive() const { return qml_ != nullptr; }
    QmlView* paneView() const { return qml_; }
    /// Turns the QML on or off (ObjectDesktop calls this when the module sends or removes it).
    void applyQml();
    void scheduleQml();
    /// A file is about to drop on an icon (highlight).
    void setFileHover(const QString& key, bool on);
    /// Keyboard navigation: arrows (Shift extends), Home/End and typing (selects by the start of the name). Scrolls the target into view.
    void moveCursor(int dx, int dy, bool extend);
    void cursorToEnd(bool last, bool extend);
    void typeSelect(const QString& text);
    /// Testing: the scroll bar's hover / pressed state (the QML draws the highlights by them).
    void debugScrollbar(bool hover, bool pressed);
    /// Testing: the icon's widget.
    QWidget* debugIcon(const QString& key) const;

    /// The content changed: the layout is computed again in a moment (changes are merged, so adding thousands of objects is fast).
    void rebuild();

    // --- virtualization: only the visible icons are widgets; the pane scrolls vertically ---
    int scrollY() const { return scrollY_; }
    void scrollTo(int y);
    /// Pane coordinates (the visible area) -> layout coordinates (with scrolling): drop and creation positions.
    QPoint toLogical(const QPoint& p) const { return p + QPoint(0, scrollY_); }
    /// Scrolls the object into view and returns its icon (testing and renaming).
    QWidget* ensureVisible(const QString& key);
    int totalItems() const { return int(slots_.size()); }
    int visibleIcons() const { return int(icons_.size()); }
    int contentHeight() const { return contentHeight_; }

protected:
    void paintEvent(QPaintEvent*) override;
    void resizeEvent(QResizeEvent*) override;
    void mousePressEvent(QMouseEvent*) override;
    void wheelEvent(QWheelEvent*) override;
    void mouseMoveEvent(QMouseEvent*) override;
    void mouseReleaseEvent(QMouseEvent*) override;
    void keyPressEvent(QKeyEvent*) override;
    void contextMenuEvent(QContextMenuEvent*) override;
    void dragEnterEvent(QDragEnterEvent*) override;
    void dragMoveEvent(QDragMoveEvent*) override;
    void dragLeaveEvent(QDragLeaveEvent*) override;
    void dropEvent(QDropEvent*) override;

private:
    struct Slot {
        QString key;
        QPoint pos;   // the top-left corner of the icon's cell in layout coordinates
    };
    void flushLayout();
    void doLayout();
    void updateScroll();
    void updateVisible();
    void showBackgroundMenu(const QPoint& globalPos, const QPoint& localPos);
    void layoutIcons();
    void applyTheme();

    ObjectDesktop* desktop_;
    QString containerKey_;
    bool onDark_;
    QSet<QString> selection_;
    bool dragActive_ = false;
    // The selection band (dragging from an empty spot)
    bool bandPressed_ = false;
    bool bandActive_ = false;
    bool bandAdditive_ = false;
    QPoint bandOrigin_;
    QRect bandRect_;
    QSet<QString> bandBase_;
    QPointer<QWidget> renameEdit_;
    QString renameKey_;
    QTimer* longPress_ = nullptr;   // a long press on an empty spot = right click
    DropState dropState_ = DropState::None;
    QHash<QString, IconWidget*> icons_;   // only the visible icons
    QList<IconWidget*> pool_;             // recyclable icons
    QVector<Slot> slots_;                 // all objects with their layout (no widgets)
    QHash<QString, int> slotIndex_;
    int scrollY_ = 0;
    int contentHeight_ = 0;
    bool layoutDirty_ = true;
    QTimer* layoutTimer_ = nullptr;
    QmlView* qml_ = nullptr;
    QTimer* qmlTimer_ = nullptr;
    QString fileHoverKey_;
    QString cursorKey_, anchorKey_;   // the keyboard focus and the start of the selection (Shift extension)
    QString typeBuf_;
    qint64 typeStamp_ = 0;
    void selectRange(const QString& anchor, const QString& cursor);
    QString qmlSource_;
    int itemsNonce_ = 0;
    QString lastVisibleSig_;
    void pushQml(QmlView* target = nullptr);
    QScrollBar* bar_ = nullptr;   // PaneScrollBar
};

/// The content of a container's window: the icon pane and the status bar (e.g. an order's summary).
class ContainerView : public QWidget {
    Q_OBJECT
public:
    ContainerView(ObjectDesktop* desktop, const QString& containerKey, QWidget* parent = nullptr);
    /// Testing: the status bar's QML view (null if the fallback).
    QmlView* statusView() const { return statusView_; }

private:
    void refreshStatus();
    void applyStatusQml();
    QmlView* statusView_ = nullptr;   // the module's status bar QML (target statusbar); a QLabel as a fallback
    QString statusSource_;

    ObjectDesktop* desktop_;
    QString key_;
    QLabel* status_;
};
