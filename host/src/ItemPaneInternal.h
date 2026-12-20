#pragma once
// ItemPane's shared internal classes and helper functions: the icon (IconWidget), the drag ghost, the rename filters and the scroll bar.
// Split: ItemPane.cpp (layout, selection, input), ItemPaneRename.cpp (renaming), ItemPaneQml.cpp (QML drawing), ContainerView.cpp (the container's window).
#include "ItemPane.h"

#include "ObjectDesktop.h"
#include "QmlView.h"
#include "ShellQml.h"
#include "Shell.h"
#include "Theme.h"

#include <QApplication>
#include <functional>
#include <QContextMenuEvent>
#include <QDateTime>
#include <QHelpEvent>
#include <QKeyEvent>
#include <QLabel>
#include <QMenu>
#include <QMouseEvent>
#include <QAction>
#include <QDragEnterEvent>
#include <QDragMoveEvent>
#include <QDropEvent>
#include <QKeySequence>
#include <QMimeData>
#include <QUrl>
#include <QBuffer>
#include <QLineEdit>
#include <QPainter>
#include <QScrollBar>
#include <QSignalBlocker>
#include <QWheelEvent>
#include <QTimer>
#include <QVBoxLayout>

constexpr int kDragThreshold = 4;

// The dimensions come from the theme (a module can change them)
inline int cellW() { return Theme::instance().metric("icon_width"); }
inline int cellH() { return Theme::instance().metric("icon_height"); }
inline int margin() { return Theme::instance().metric("icon_margin"); }
inline int iconSize() { return Theme::instance().metric("icon_size"); }

// The rename keys: Enter confirms and Esc cancels. Both are consumed here: QLineEdit would let Enter through,
// and the pane would take it as the "open object" command.
class RenameKeyFilter : public QObject {
public:
    RenameKeyFilter(QObject* parent, std::function<void(bool)> finish) : QObject(parent), finish_(std::move(finish)) {}

protected:
    bool eventFilter(QObject* o, QEvent* e) override {
        if (e->type() == QEvent::KeyPress || e->type() == QEvent::KeyRelease) {
            const int key = static_cast<QKeyEvent*>(e)->key();
            if (key == Qt::Key_Escape || key == Qt::Key_Return || key == Qt::Key_Enter) {
                if (e->type() == QEvent::KeyPress) finish_(key != Qt::Key_Escape);
                return true;
            }
        }
        return QObject::eventFilter(o, e);
    }

private:
    std::function<void(bool)> finish_;
};

// Losing the QML editor's focus confirms the name: the text is read from the QML's field (field.text)
class RenameFocusFilter : public QObject {
public:
    RenameFocusFilter(QmlView* view, std::function<void(const QString&)> commit) : QObject(view), view_(view), commit_(std::move(commit)) {}

protected:
    bool eventFilter(QObject* o, QEvent* e) override {
        if (e->type() == QEvent::FocusOut && static_cast<QFocusEvent*>(e)->reason() != Qt::PopupFocusReason && view_->isVisible()) {
            const QObject* field = view_->findObject("field");
            commit_(field ? field->property("text").toString() : QString());
        }
        return QObject::eventFilter(o, e);
    }

private:
    QmlView* view_;
    std::function<void(const QString&)> commit_;
};

// --- The drag ghost: the icon's image that follows the mouse above all windows ---------------

class DragGhost : public QWidget {
public:
    DragGhost(const QPixmap& pm, QWidget* parent) : QWidget(parent), pm_(pm) {
        setAttribute(Qt::WA_TransparentForMouseEvents);
        resize(pm.size() / pm.devicePixelRatio());
    }

protected:
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.setOpacity(0.85);
        p.drawPixmap(0, 0, pm_);
    }

private:
    QPixmap pm_;
};

// --- Icon ----------------------------------------------------------------------------------------

class IconWidget : public QWidget {
public:
    // (Q_OBJECT is not needed: the timer is connected with a lambda)
    IconWidget(ItemPane* pane, const QString& key) : QWidget(pane), pane_(pane), key_(key) {
        longPress_.setSingleShot(true);
        connect(&longPress_, &QTimer::timeout, this, [this] { onLongPress(); });
        setAcceptDrops(true);   // files from a file manager (only for types with accepts_files)
        setFixedSize(cellW(), cellH());
        setFocusPolicy(Qt::ClickFocus);
        setCursor(Qt::PointingHandCursor);
        refresh();
    }

    ~IconWidget() override {
        if (dragging_) endDrag();
    }

    const QString& key() const { return key_; }

    // Recycling (virtualization): the same widget gets a new object. An ongoing drag or press is not recycled.
    bool busy() const { return dragging_ || pressed_; }

    void rebind(const QString& key) {
        key_ = key;
        longPress_.stop();
        pressed_ = dragging_ = toggleOnRelease_ = collapseOnRelease_ = false;
        fileHover_ = false;
        refresh();
    }

    // When the theme changes: new size and image
    void applyTheme() {
        setFixedSize(cellW(), cellH());
        refresh();
    }

    void refresh() {
        const SceneItem* item = pane_->objects()->scene()->find(key_);
        if (!item) return;
        name_ = item->name;
        icon_ = pane_->objects()->iconPixmap(*item, pane_->onDark());
        setToolTip(item->tooltip.isEmpty() ? item->type + ": " + item->name : item->tooltip);
        update();
        pane_->scheduleQml();
    }

protected:
    // The module's QML draws the icon (iconpane.qml); the widget is then a transparent input layer
    void paintEvent(QPaintEvent*) override {
        if (pane_->qmlActive()) return;
        QPainter p(this);
        render(p, false);
    }

public:
    // Drawing the icon with QPainter: the fallback drawing (no QML) and the drag ghost (`ghost`: no dimming or highlights)
    void render(QPainter& p, bool ghost) {
        p.setRenderHint(QPainter::Antialiasing);
        p.setRenderHint(QPainter::SmoothPixmapTransform);
        if (!ghost && pane_->dragActive() && pane_->isSelected(key_)) p.setOpacity(0.35);
        if (!ghost && fileHover_) {   // a file is about to drop on this icon
            QColor ok = Theme::instance().color("drop_accept");
            p.setPen(QPen(ok, 2));
            ok.setAlpha(60);
            p.setBrush(ok);
            p.drawRoundedRect(rect().adjusted(2, 2, -3, -3), 8, 8);
        }
        if (!ghost && pane_->isSelected(key_)) {
            QColor accent = Theme::instance().color("accent");
            accent.setAlpha(180);
            p.setPen(accent);
            accent.setAlpha(70);
            p.setBrush(accent);
            p.drawRoundedRect(rect().adjusted(2, 2, -3, -3), 8, 8);
        }
        p.drawPixmap((width() - icon_.width() / icon_.devicePixelRatio()) / 2, 8, icon_);
        p.setPen(Theme::instance().color(pane_->onDark() ? "desktop_text" : "panel_text"));
        const int textY = 8 + iconSize() + 6;
        p.drawText(QRect(4, textY, width() - 8, height() - textY - 4), Qt::AlignHCenter | Qt::AlignTop | Qt::TextWordWrap, name_);
    }

protected:
    void mousePressEvent(QMouseEvent* e) override {
        setFocus();
        toggleOnRelease_ = false;
        collapseOnRelease_ = false;
        const bool additive = e->modifiers() & (Qt::ControlModifier | Qt::ShiftModifier);
        if (e->button() == Qt::LeftButton && additive) {
            toggleOnRelease_ = true;   // Ctrl/Shift+click adds to or removes from the selection (dragging does not change the selection)
        } else if (!pane_->isSelected(key_)) {
            pane_->select(key_);
        } else if (e->button() == Qt::LeftButton) {
            collapseOnRelease_ = true;   // a click on a selected icon without dragging selects only it
        }
        if (e->button() == Qt::LeftButton) {
            pressGlobal_ = e->globalPosition().toPoint();
            grabOffset_ = e->position().toPoint();
            pressed_ = true;
            const int ms = Theme::instance().timing("long_press");   // touch screen: a long press = right click
            if (ms > 0) longPress_.start(ms);
        }
    }

    void mouseMoveEvent(QMouseEvent* e) override {
        if (!pressed_ || !(e->buttons() & Qt::LeftButton)) return;
        const QPoint global = e->globalPosition().toPoint();
        if (!dragging_) {
            if ((global - pressGlobal_).manhattanLength() < kDragThreshold) return;
            longPress_.stop();
            toggleOnRelease_ = collapseOnRelease_ = false;
            if (!pane_->isSelected(key_)) pane_->select(key_);
            startDrag();
        }
        ghost_->move(ghost_->parentWidget()->mapFromGlobal(global - grabOffset_));
        // The target pane's highlight: green = accepts, red = does not
        ItemPane* target = pane_->objects()->paneAt(global);
        if (target != hover_) {
            if (hover_) hover_->setDropState(ItemPane::DropState::None);
            hover_ = target;
        }
        if (hover_ && hover_ != hoverChecked_) {   // is the whole selection acceptable to the target: computed only when the target changes (the selection can be large)
            hoverChecked_ = hover_;
            hoverOk_ = pane_->selectionAccepted(hover_->containerKey(), key_);
        }
        if (hover_) hover_->setDropState(hoverOk_ ? ItemPane::DropState::Accept : ItemPane::DropState::Deny);
        QApplication::changeOverrideCursor(hover_ && hover_->property("denied").toBool() ? Qt::ForbiddenCursor : Qt::ClosedHandCursor);
    }

    void mouseReleaseEvent(QMouseEvent* e) override {
        longPress_.stop();
        pressed_ = false;
        if (!dragging_) {
            if (toggleOnRelease_) pane_->toggleSelect(key_);
            else if (collapseOnRelease_) pane_->select(key_);
            toggleOnRelease_ = collapseOnRelease_ = false;
            return;
        }
        const QPoint global = e->globalPosition().toPoint();
        ItemPane* target = pane_->objects()->paneAt(global);
        const bool copy = e->modifiers() & Qt::ControlModifier;
        const QPoint dropPos = target ? target->toLogical(target->mapFromGlobal(global - grabOffset_)) : QPoint();   // taking scrolling into account
        endDrag();
        if (!target) return;   // not over a pane: cancelled
        pane_->dropSelection(key_, target->containerKey(), QPoint(qMax(0, dropPos.x()), qMax(0, dropPos.y())), copy);
    }

    void mouseDoubleClickEvent(QMouseEvent* e) override {
        if (e->button() == Qt::LeftButton) pane_->objects()->openItem(key_);
    }

    void keyPressEvent(QKeyEvent* e) override {
        if (e->key() == Qt::Key_Return || e->key() == Qt::Key_Enter) pane_->openSelection(key_);
        else if (e->key() == Qt::Key_Delete) pane_->deleteSelection(key_);
        else if (e->key() == Qt::Key_F2) pane_->beginRename(key_);
        else QApplication::sendEvent(pane_, e);   // Ctrl+A, Esc, paging: the pane handles them
    }

    void contextMenuEvent(QContextMenuEvent* e) override { showMenu(e->globalPos()); }

    // Tooltip: the module's QML (tooltip) or Qt's own as a fallback
    bool event(QEvent* e) override {
        if (e->type() == QEvent::ToolTip) {
            if (pane_->objects()->showTooltip(toolTip(), static_cast<QHelpEvent*>(e)->globalPos())) return true;
        } else if (e->type() == QEvent::Leave || e->type() == QEvent::MouseButtonPress || e->type() == QEvent::Wheel) {
            pane_->objects()->hideTooltip();
        }
        return QWidget::event(e);
    }

    // Dropping files from a file manager: only local files are accepted and only for types with accepts_files
    static QStringList localFiles(const QMimeData* mime) {
        QStringList files;
        if (!mime || !mime->hasUrls()) return files;
        for (const QUrl& u : mime->urls()) if (u.isLocalFile() && files.size() < 100) files << u.toLocalFile();
        return files;
    }

    // If this object does not accept files, the drop is passed on to the pane (background: dropping into the folder or onto the desktop)
    void dragEnterEvent(QDragEnterEvent* e) override {
        if (localFiles(e->mimeData()).isEmpty()) return;
        if (!pane_->objects()->acceptsFiles(key_)) {
            QDragEnterEvent f(mapToParent(e->position().toPoint()), e->possibleActions(), e->mimeData(), e->buttons(), e->modifiers());
            QApplication::sendEvent(pane_, &f);
            forwarded_ = f.isAccepted();
            e->setAccepted(forwarded_);
            if (forwarded_) e->setDropAction(f.dropAction());
            return;
        }
        e->setDropAction(Qt::CopyAction);
        e->accept();
        fileHover_ = true;
        pane_->setFileHover(key_, true);
        update();
    }

    void dragMoveEvent(QDragMoveEvent* e) override {
        if (forwarded_) {
            QDragMoveEvent f(mapToParent(e->position().toPoint()), e->possibleActions(), e->mimeData(), e->buttons(), e->modifiers());
            QApplication::sendEvent(pane_, &f);
            e->setAccepted(f.isAccepted());
            if (f.isAccepted()) e->setDropAction(f.dropAction());
        } else if (fileHover_) {
            e->setDropAction(Qt::CopyAction);
            e->accept();
        }
    }

    void dragLeaveEvent(QDragLeaveEvent* e) override {
        if (forwarded_) {
            forwarded_ = false;
            QApplication::sendEvent(pane_, e);
        }
        fileHover_ = false;
        pane_->setFileHover(key_, false);
        update();
    }

    void dropEvent(QDropEvent* e) override {
        if (forwarded_) {
            forwarded_ = false;
            QDropEvent f(mapToParent(e->position().toPoint()), e->possibleActions(), e->mimeData(), e->buttons(), e->modifiers());
            QApplication::sendEvent(pane_, &f);
            e->setAccepted(f.isAccepted());
            if (f.isAccepted()) e->setDropAction(f.dropAction());
            return;
        }
        fileHover_ = false;
        pane_->setFileHover(key_, false);
        update();
        const QStringList files = localFiles(e->mimeData());
        if (files.isEmpty() || !pane_->objects()->acceptsFiles(key_)) return;
        e->setDropAction(Qt::CopyAction);
        e->accept();
        pane_->select(key_);
        pane_->objects()->sendFilesDropped(key_, files);
    }

private:
    void showMenu(const QPoint& globalPos) {
        if (!pane_->isSelected(key_)) pane_->select(key_);
        pane_->objects()->popupMenu(globalPos, pane_->objects()->itemMenu(key_), [this, pane = pane_, key = key_](int, const MenuEntry& entry) {
            if (entry.id == "delete") pane->deleteSelection(key);   // the whole selection
            else pane->objects()->triggerItemMenu(key, entry);
        });
    }

    // A long press did not drag: opens the menu like a right click; the release no longer changes the selection
    void onLongPress() {
        if (!pressed_ || dragging_) return;
        pressed_ = false;
        toggleOnRelease_ = collapseOnRelease_ = false;
        showMenu(pressGlobal_);
    }

    void startDrag() {
        dragging_ = true;
        pane_->setDragActive(true);
        QWidget* top = pane_->objects()->shell();
        const qreal dpr = devicePixelRatioF();
        QPixmap pm(size() * dpr);   // the ghost is drawn here: in QML mode the widget is transparent
        pm.setDevicePixelRatio(dpr);
        pm.fill(Qt::transparent);
        {
            QPainter gp(&pm);
            render(gp, true);
        }
        const int count = int(pane_->selection().size());
        if (count > 1) {   // the counter tells how many objects are being dragged
            QPainter p(&pm);
            p.setRenderHint(QPainter::Antialiasing);
            const qreal r = pm.devicePixelRatio();
            const QRectF badge(pm.width() / r - 24, 2, 22, 22);
            p.setPen(Qt::NoPen);
            p.setBrush(Theme::instance().color("accent"));
            p.drawEllipse(badge);
            p.setPen(Qt::white);
            p.drawText(badge, Qt::AlignCenter, QString::number(count));
        }
        QString iconUrl;
        if (const SceneItem* item = pane_->objects()->scene()->find(key_)) iconUrl = pane_->objects()->iconDataUrl(*item, pane_->onDark());
        ghost_ = pane_->objects()->createGhost(iconUrl, name_, count, size());   // the module's QML (dragghost); as a fallback the ghost is drawn here
        if (!ghost_) ghost_ = new DragGhost(pm, top);
        ghost_->show();
        ghost_->raise();
        QApplication::setOverrideCursor(Qt::ClosedHandCursor);
        update();
    }

    void endDrag() {
        dragging_ = false;
        pane_->setDragActive(false);
        if (hover_) hover_->setDropState(ItemPane::DropState::None);
        hover_ = nullptr;
        hoverChecked_ = nullptr;
        delete ghost_;
        ghost_ = nullptr;
        QApplication::restoreOverrideCursor();
        update();
    }

    ItemPane* pane_;
    QString key_;
    QString name_;
    QPixmap icon_;
    bool pressed_ = false;
    bool dragging_ = false;
    bool toggleOnRelease_ = false;
    bool collapseOnRelease_ = false;
    bool fileHover_ = false;
    bool forwarded_ = false;   // a file drag is passed on to the pane
    QPoint pressGlobal_;
    QTimer longPress_;
    QPoint grabOffset_;
    QWidget* ghost_ = nullptr;
    QPointer<ItemPane> hover_;
    QPointer<ItemPane> hoverChecked_;
    bool hoverOk_ = false;
};

// The scroll bar: Qt handles dragging, paging and keys; in QML mode the bar is invisible and the QML draws it (iconpane.qml, `scrollbar`)
class PaneScrollBar : public QScrollBar {
public:
    PaneScrollBar(QWidget* parent, std::function<void()> changed) : QScrollBar(Qt::Vertical, parent), changed_(std::move(changed)) {
        setAttribute(Qt::WA_Hover);
        connect(this, &QScrollBar::sliderPressed, this, [this] { changed_(); });
        connect(this, &QScrollBar::sliderReleased, this, [this] { changed_(); });
    }
    bool invisiblePaint = false;
    bool hovered() const { return hovered_; }

protected:
    void paintEvent(QPaintEvent* e) override {
        if (!invisiblePaint) QScrollBar::paintEvent(e);
    }
    void enterEvent(QEnterEvent* e) override { hovered_ = true; changed_(); QScrollBar::enterEvent(e); }
    void leaveEvent(QEvent* e) override { hovered_ = false; changed_(); QScrollBar::leaveEvent(e); }

private:
    std::function<void()> changed_;
    bool hovered_ = false;
};

