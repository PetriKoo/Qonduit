#include "ItemPaneInternal.h"

// --- Pane -----------------------------------------------------------------------------------------

ItemPane::ItemPane(ObjectDesktop* desktop, const QString& containerKey, bool onDark, QWidget* parent)
    : QWidget(parent), desktop_(desktop), containerKey_(containerKey), onDark_(onDark) {
    setFocusPolicy(Qt::ClickFocus);
    setAcceptDrops(true);   // files from a file manager onto the background (if the container accepts them)
    if (!onDark) {   // the folder window's light background; the desktop is transparent (the wallpaper shows)
        setAutoFillBackground(true);
    }
    bar_ = new PaneScrollBar(this, [this] { scheduleQml(); });
    bar_->hide();
    connect(bar_, &QScrollBar::valueChanged, this, [this](int v) { scrollTo(v); });
    layoutTimer_ = new QTimer(this);
    layoutTimer_->setSingleShot(true);
    layoutTimer_->setInterval(20);   // merges consecutive changes: adding thousands of objects does not compute the layout after every object
    connect(layoutTimer_, &QTimer::timeout, this, &ItemPane::flushLayout);
    qmlTimer_ = new QTimer(this);
    qmlTimer_->setSingleShot(true);
    qmlTimer_->setInterval(0);
    connect(qmlTimer_, &QTimer::timeout, this, [this] { pushQml(); });
    Scene* scene = desktop_->scene();
    connect(scene, &Scene::childrenChanged, this, [this](const QString& parentKey) {
        if (parentKey == containerKey_) rebuild();
    });
    connect(scene, &Scene::itemChanged, this, [this](const QString& key) {
        if (auto* icon = icons_.value(key)) icon->refresh();
    });
    connect(&Theme::instance(), &Theme::changed, this, &ItemPane::applyTheme);
    applyTheme();
    rebuild();
    applyQml();
}

// The background color, icon size and layout from the theme
void ItemPane::applyTheme() {
    if (!onDark_) {
        QPalette pal = palette();
        pal.setColor(QPalette::Window, Theme::instance().color("panel_bg"));
        setPalette(pal);
    }
    for (IconWidget* icon : std::as_const(icons_)) icon->applyTheme();
    layoutDirty_ = true;
    flushLayout();
    update();
    lastVisibleSig_.clear();   // the icons' images can change (tint)
    scheduleQml();
}

// The content changed: the layout is computed in a moment, all at once
void ItemPane::rebuild() {
    layoutDirty_ = true;
    if (!layoutTimer_->isActive()) layoutTimer_->start();
}

void ItemPane::flushLayout() {
    layoutTimer_->stop();
    if (layoutDirty_) doLayout();
}

// Computes the positions of all objects (no widgets): auto-layout icons fill rows by the width, fixed ones stay
// in place. Then the scrolling and the widgets of the visible icons are updated.
void ItemPane::doLayout() {
    layoutDirty_ = false;
    Scene* scene = desktop_->scene();
    const QStringList keys = scene->children(containerKey_);
    const int cw = cellW(), ch = cellH(), mg = margin();
    const int availW = width() - bar_->sizeHint().width();   // the scroll bar's space is always reserved
    slots_.clear();
    slots_.reserve(keys.size());
    slotIndex_.clear();
    slotIndex_.reserve(keys.size());
    int x = mg, y = mg, bottom = 0;
    for (const QString& key : keys) {
        const SceneItem* item = scene->find(key);
        if (!item || item->hidden) continue;
        QPoint pos;
        if (item->hasPos) {
            pos = QPoint(qMax(0, item->pos.x()), qMax(0, item->pos.y()));
        } else {
            if (x > mg && x + cw > availW - mg) {
                x = mg;
                y += ch;
            }
            pos = QPoint(x, y);
            x += cw;
        }
        slotIndex_.insert(key, int(slots_.size()));
        slots_.append({key, pos});
        bottom = qMax(bottom, pos.y() + ch);
    }
    contentHeight_ = bottom + mg;
    for (auto it = selection_.begin(); it != selection_.end();) {   // removed objects out of the selection
        if (slotIndex_.contains(*it)) ++it;
        else it = selection_.erase(it);
    }
    updateScroll();
    updateVisible();
}

void ItemPane::updateScroll() {
    const int maxScroll = qMax(0, contentHeight_ - height());
    scrollY_ = qBound(0, scrollY_, maxScroll);
    const int w = bar_->sizeHint().width();
    bar_->setGeometry(width() - w, 0, w, height());
    QSignalBlocker block(bar_);
    bar_->setRange(0, maxScroll);
    bar_->setPageStep(qMax(1, height()));
    bar_->setSingleStep(cellH());
    bar_->setValue(scrollY_);
    bar_->setVisible(maxScroll > 0);
    bar_->raise();
    scheduleQml();
}

// Creates widgets only for the icons that are visible (and one row around them) and recycles the others
void ItemPane::updateVisible() {
    const int ch = cellH();
    const int top = scrollY_ - ch, bottom = scrollY_ + height() + ch;
    QSet<QString> wanted;
    QList<const Slot*> visible;
    for (const Slot& slot : std::as_const(slots_)) {
        if (slot.pos.y() <= bottom && slot.pos.y() + ch >= top) {
            wanted.insert(slot.key);
            visible.append(&slot);
        }
    }
    for (auto it = icons_.begin(); it != icons_.end();) {
        if (wanted.contains(it.key()) || it.value()->busy()) {
            ++it;
            continue;
        }
        it.value()->hide();
        pool_.append(it.value());
        it = icons_.erase(it);
    }
    while (pool_.size() > 200) delete pool_.takeLast();
    for (const Slot* slot : std::as_const(visible)) {
        IconWidget* icon = icons_.value(slot->key);
        if (!icon) {
            if (pool_.isEmpty()) {
                icon = new IconWidget(this, slot->key);
            } else {
                icon = pool_.takeLast();
                icon->rebind(slot->key);
                icon->applyTheme();
            }
            icons_.insert(slot->key, icon);
            icon->show();
        }
        icon->move(slot->pos - QPoint(0, scrollY_));
    }
    // The pane's fixed scroll bar stays on top of the icons
    bar_->raise();
    scheduleQml();
}

void ItemPane::scrollTo(int y) {
    flushLayout();
    const int maxScroll = qMax(0, contentHeight_ - height());
    y = qBound(0, y, maxScroll);
    if (y == scrollY_) return;
    scrollY_ = y;
    if (renameEdit_) renameEdit_->deleteLater();   // scrolling cancels an unfinished rename
    {
        QSignalBlocker block(bar_);
        bar_->setValue(y);
    }
    updateVisible();
}

QWidget* ItemPane::ensureVisible(const QString& key) {
    flushLayout();
    const int idx = slotIndex_.value(key, -1);
    if (idx < 0) return nullptr;
    const int y = slots_[idx].pos.y(), ch = cellH();
    if (y < scrollY_ || y + ch > scrollY_ + height()) scrollTo(y - margin());
    updateVisible();
    return icons_.value(key);
}

void ItemPane::wheelEvent(QWheelEvent* e) {
    if (e->modifiers() & Qt::ControlModifier) {   // Ctrl+wheel: an icon size change request to the module (the dimensions are theme)
        if (e->angleDelta().y() != 0) desktop_->requestZoom(e->angleDelta().y() > 0 ? 1 : -1);
        e->accept();
        return;
    }
    if (bar_->maximum() > 0) bar_->setValue(bar_->value() - int(e->angleDelta().y() / 120.0 * cellH()));
    e->accept();
}

void ItemPane::setDropState(DropState state) {
    dropState_ = state;
    setProperty("denied", state == DropState::Deny);
    update();
    scheduleQml();
}

void ItemPane::setSelection(const QStringList& keys) {
    const QSet<QString> now(keys.begin(), keys.end());
    if (now == selection_) return;
    const QSet<QString> changed = (now - selection_) + (selection_ - now);
    selection_ = now;
    for (const QString& k : changed) if (auto* i = icons_.value(k)) i->update();
    scheduleQml();
}

void ItemPane::select(const QString& key) {
    cursorKey_ = anchorKey_ = key;
    setSelection(key.isEmpty() ? QStringList() : QStringList{key});
}

void ItemPane::clearSelection() { setSelection({}); }

void ItemPane::toggleSelect(const QString& key) {
    cursorKey_ = anchorKey_ = key;
    QStringList keys(selection_.begin(), selection_.end());
    if (selection_.contains(key)) keys.removeAll(key);
    else keys << key;
    setSelection(keys);
}

// --- Keyboard navigation -------------------------------------------------------------------

void ItemPane::selectRange(const QString& anchor, const QString& cursor) {
    const int a = slotIndex_.value(anchor, -1), b = slotIndex_.value(cursor, -1);
    if (a < 0 || b < 0) return;
    QStringList keys;
    for (int i = qMin(a, b); i <= qMax(a, b); ++i) keys << slots_[i].key;
    setSelection(keys);
}

void ItemPane::moveCursor(int dx, int dy, bool extend) {
    flushLayout();
    if (slots_.isEmpty()) return;
    int cur = selection_.isEmpty() ? -1 : slotIndex_.value(cursorKey_, -1);   // without a selection start from the edge
    if (cur < 0 && !selection_.isEmpty()) cur = slotIndex_.value(selection().last(), -1);   // selected with the mouse: move from there
    int next;
    if (cur < 0) {
        next = (dx > 0 || dy > 0) ? 0 : int(slots_.size()) - 1;
    } else if (dy == 0) {
        next = qBound(0, cur + dx, int(slots_.size()) - 1);   // left/right: in order (in auto layout row by row)
    } else {
        const QPoint c = slots_[cur].pos;
        next = cur;
        long best = -1;
        for (int i = 0; i < slots_.size(); ++i) {   // up/down: the nearest icon in that direction; vertical distance first, the sideways difference second
            const QPoint d = slots_[i].pos - c;
            if ((dy > 0 && d.y() <= 0) || (dy < 0 && d.y() >= 0)) continue;
            const long score = long(qAbs(d.y())) * 4 + qAbs(d.x());
            if (best < 0 || score < best) { best = score; next = i; }
        }
    }
    const QString key = slots_[next].key;
    const QString anchor = extend && !anchorKey_.isEmpty() ? anchorKey_ : key;
    cursorKey_ = key;
    anchorKey_ = anchor;
    if (extend) selectRange(anchor, key);
    else setSelection(QStringList{key});
    ensureVisible(key);
}

void ItemPane::cursorToEnd(bool last, bool extend) {
    flushLayout();
    if (slots_.isEmpty()) return;
    const QString key = last ? slots_.last().key : slots_.first().key;
    const QString anchor = extend && !anchorKey_.isEmpty() ? anchorKey_ : key;
    cursorKey_ = key;
    anchorKey_ = anchor;
    if (extend) selectRange(anchor, key);
    else setSelection(QStringList{key});
    ensureVisible(key);
}

// Typing selects the first name that starts with the typed text (case-insensitive); a pause over 0.8 s starts over
void ItemPane::typeSelect(const QString& text) {
    flushLayout();
    const qint64 now = QDateTime::currentMSecsSinceEpoch();
    if (now - typeStamp_ > 800) typeBuf_.clear();
    typeStamp_ = now;
    typeBuf_ += text.toLower();
    if (slots_.isEmpty()) return;
    const int cur = slotIndex_.value(cursorKey_, -1);
    const int n = int(slots_.size());
    bool repeated = typeBuf_.size() > 1;   // the same letter repeatedly: cycle through the ones starting with that letter
    for (const QChar ch : typeBuf_) if (ch != typeBuf_.at(0)) repeated = false;
    const QString prefix = repeated ? typeBuf_.left(1) : typeBuf_;
    const int start = typeBuf_.size() == 1 || repeated ? cur + 1 : qMax(cur, 0);
    Scene* scene = desktop_->scene();
    for (int k = 0; k < n; ++k) {
        const int i = ((start + k) % n + n) % n;
        const SceneItem* item = scene->find(slots_[i].key);
        if (item && item->name.toLower().startsWith(prefix)) {
            cursorKey_ = anchorKey_ = slots_[i].key;
            setSelection(QStringList{slots_[i].key});
            ensureVisible(slots_[i].key);
            return;
        }
    }
}

void ItemPane::selectAll() { setSelection(desktop_->scene()->children(containerKey_)); }

void ItemPane::selectInRect(const QRect& rect, bool additive) {
    flushLayout();
    QSet<QString> now;
    if (additive) now = bandPressed_ ? bandBase_ : selection_;   // while dragging a band the original selection, otherwise the current one
    const QRect logical = rect.translated(0, scrollY_);
    const int cw = cellW(), ch = cellH();
    for (const Slot& slot : std::as_const(slots_)) {
        if (QRect(slot.pos, QSize(cw, ch)).intersects(logical)) now.insert(slot.key);
    }
    setSelection(QStringList(now.begin(), now.end()));
}

QStringList ItemPane::selection() const {
    QStringList out;
    for (const QString& k : desktop_->scene()->children(containerKey_)) if (selection_.contains(k)) out << k;
    return out;
}

bool ItemPane::selectionAccepted(const QString& targetKey, const QString& primary) const {
    QStringList keys = selection();
    if (!keys.contains(primary)) keys = QStringList{primary};
    for (const QString& k : keys) if (!desktop_->scene()->accepts(targetKey, k)) return false;
    return true;
}

void ItemPane::dropSelection(const QString& primary, const QString& targetKey, const QPoint& pos, bool copy) {
    QStringList keys = selection();
    if (!keys.contains(primary)) keys = QStringList{primary};
    keys.removeAll(primary);
    keys.prepend(primary);   // the primary first
    flushLayout();
    const int baseIdx = slotIndex_.value(primary, -1);
    QList<DropItem> items;
    for (const QString& k : std::as_const(keys)) {
        const int idx = slotIndex_.value(k, -1);
        const QPoint offset = idx >= 0 && baseIdx >= 0 ? slots_[idx].pos - slots_[baseIdx].pos : QPoint();   // the icons' relative layout is kept
        const QPoint p = k == primary ? pos : pos + offset;
        items.append({k, QPoint(qMax(0, p.x()), qMax(0, p.y()))});
    }
    desktop_->requestDrop(items, targetKey, copy);
}

void ItemPane::setDragActive(bool active) {
    dragActive_ = active;
    for (const QString& k : std::as_const(selection_)) if (auto* i = icons_.value(k)) i->update();
    scheduleQml();
}

void ItemPane::deleteSelection(const QString& fallback) {
    QStringList keys = selection();
    if (!keys.contains(fallback)) keys = QStringList{fallback};
    desktop_->requestDelete(keys);
}

void ItemPane::openSelection(const QString& fallback) {
    QStringList keys = selection();
    if (!keys.contains(fallback)) keys = QStringList{fallback};
    for (const QString& k : keys) desktop_->openItem(k);
}

void ItemPane::paintEvent(QPaintEvent*) {
    if (qml_) return;   // the selection band and the drop highlight are in the QML
    QPainter p(this);
    if (bandActive_) {   // the selection band
        QColor accent = Theme::instance().color("accent");
        p.setPen(accent);
        accent.setAlpha(60);
        p.setBrush(accent);
        p.drawRect(bandRect_.normalized().adjusted(0, 0, -1, -1));
    }
    // No highlight on the desktop (it would cover the whole screen); the forbidden cursor tells about a rejection.
    // In a container window a thin border shows where the icon is about to drop.
    if (dropState_ == DropState::None || containerKey_ == Scene::rootKey()) return;
    p.setPen(QPen(Theme::instance().color(dropState_ == DropState::Accept ? "drop_accept" : "drop_deny"), 2));
    p.setBrush(Qt::NoBrush);
    p.drawRect(rect().adjusted(1, 1, -2, -2));
}

void ItemPane::resizeEvent(QResizeEvent* e) {
    QWidget::resizeEvent(e);
    layoutDirty_ = true;   // the width affects the wrapping, the height the visible area
    flushLayout();
    if (qml_) qml_->setGeometry(rect());
    scheduleQml();
}

void ItemPane::mousePressEvent(QMouseEvent* e) {
    setFocus();
    bandAdditive_ = e->modifiers() & (Qt::ControlModifier | Qt::ShiftModifier);
    if (e->button() == Qt::LeftButton) {
        bandPressed_ = true;
        bandActive_ = false;
        bandOrigin_ = e->position().toPoint();
        bandBase_ = selection_;
        if (!bandAdditive_) clearSelection();   // a click on an empty spot clears the selection
        const int ms = Theme::instance().timing("long_press");   // a long press on an empty spot = right click
        if (ms > 0) {
            if (!longPress_) {
                longPress_ = new QTimer(this);
                longPress_->setSingleShot(true);
                connect(longPress_, &QTimer::timeout, this, [this] {
                    if (!bandPressed_ || bandActive_) return;
                    bandPressed_ = false;
                    showBackgroundMenu(mapToGlobal(bandOrigin_), bandOrigin_);
                });
            }
            longPress_->start(ms);
        }
    }
    QWidget::mousePressEvent(e);
}

void ItemPane::mouseMoveEvent(QMouseEvent* e) {
    if (!bandPressed_ || !(e->buttons() & Qt::LeftButton)) return;
    const QPoint pos = e->position().toPoint();
    if (!bandActive_ && (pos - bandOrigin_).manhattanLength() < kDragThreshold) return;
    if (longPress_) longPress_->stop();
    bandActive_ = true;
    bandRect_ = QRect(bandOrigin_, pos).normalized();
    selectInRect(bandRect_, bandAdditive_);
    update();
    scheduleQml();
}

void ItemPane::mouseReleaseEvent(QMouseEvent* e) {
    if (longPress_) longPress_->stop();
    if (e->button() == Qt::LeftButton && bandPressed_) {
        bandPressed_ = false;
        if (bandActive_) {
            bandActive_ = false;
            update();
            scheduleQml();
        }
    }
    QWidget::mouseReleaseEvent(e);
}

void ItemPane::keyPressEvent(QKeyEvent* e) {
    if (e->matches(QKeySequence::SelectAll)) selectAll();
    else if (e->matches(QKeySequence::Copy) && !selection_.isEmpty()) desktop_->requestClipboard("copy", selection(), containerKey_);
    else if (e->matches(QKeySequence::Cut) && !selection_.isEmpty()) desktop_->requestClipboard("cut", selection(), containerKey_);
    else if (e->matches(QKeySequence::Paste)) desktop_->requestClipboard("paste", {}, containerKey_);
    else if (e->key() == Qt::Key_Escape) clearSelection();
    else if (e->key() == Qt::Key_Right && !(e->modifiers() & Qt::ControlModifier)) moveCursor(1, 0, e->modifiers() & Qt::ShiftModifier);
    else if (e->key() == Qt::Key_Left && !(e->modifiers() & Qt::ControlModifier)) moveCursor(-1, 0, e->modifiers() & Qt::ShiftModifier);
    else if (e->key() == Qt::Key_Down) moveCursor(0, 1, e->modifiers() & Qt::ShiftModifier);
    else if (e->key() == Qt::Key_Up) moveCursor(0, -1, e->modifiers() & Qt::ShiftModifier);
    else if (e->key() == Qt::Key_Home && !(e->modifiers() & Qt::ControlModifier)) cursorToEnd(false, e->modifiers() & Qt::ShiftModifier);
    else if (e->key() == Qt::Key_End && !(e->modifiers() & Qt::ControlModifier)) cursorToEnd(true, e->modifiers() & Qt::ShiftModifier);
    else if (e->key() == Qt::Key_PageDown) scrollTo(scrollY_ + height() - cellH());
    else if (e->key() == Qt::Key_PageUp) scrollTo(scrollY_ - height() + cellH());
    else if (e->key() == Qt::Key_Home && (e->modifiers() & Qt::ControlModifier)) scrollTo(0);
    else if (e->key() == Qt::Key_End && (e->modifiers() & Qt::ControlModifier)) scrollTo(contentHeight_);
    else if (e->key() == Qt::Key_F2 && selection_.size() == 1) beginRename(*selection_.begin());
    else if (e->key() == Qt::Key_Delete && !selection_.isEmpty()) deleteSelection(*selection_.begin());
    else if ((e->key() == Qt::Key_Return || e->key() == Qt::Key_Enter) && !selection_.isEmpty()) openSelection(*selection_.begin());
    else if (!e->text().isEmpty() && e->text().at(0).isPrint() && !(e->modifiers() & (Qt::ControlModifier | Qt::AltModifier | Qt::MetaModifier))) typeSelect(e->text());
    else QWidget::keyPressEvent(e);
}

// Dropping files on the pane's background (a folder window or the desktop), if the container accepts them: the event background_files_dropped to the module
static QStringList droppedFiles(const QMimeData* mime) {
    QStringList files;
    if (!mime || !mime->hasUrls()) return files;
    for (const QUrl& u : mime->urls()) if (u.isLocalFile() && files.size() < 200) files << u.toLocalFile();
    return files;
}

void ItemPane::dragEnterEvent(QDragEnterEvent* e) {
    if (droppedFiles(e->mimeData()).isEmpty() || !desktop_->acceptsBackgroundFiles(containerKey_)) return;
    e->setDropAction(Qt::CopyAction);
    e->accept();
    setDropState(DropState::Accept);
}

void ItemPane::dragMoveEvent(QDragMoveEvent* e) {
    if (droppedFiles(e->mimeData()).isEmpty() || !desktop_->acceptsBackgroundFiles(containerKey_)) return;
    e->setDropAction(Qt::CopyAction);
    e->accept();
}

void ItemPane::dragLeaveEvent(QDragLeaveEvent*) { setDropState(DropState::None); }

void ItemPane::dropEvent(QDropEvent* e) {
    setDropState(DropState::None);
    const QStringList files = droppedFiles(e->mimeData());
    if (files.isEmpty() || !desktop_->acceptsBackgroundFiles(containerKey_)) return;
    e->setDropAction(Qt::CopyAction);
    e->accept();
    desktop_->sendBackgroundFilesDropped(containerKey_, files, toLogical(e->position().toPoint()));
}

void ItemPane::contextMenuEvent(QContextMenuEvent* e) { showBackgroundMenu(e->globalPos(), e->pos()); }

void ItemPane::debugScrollbar(bool hover, bool pressed) {
    QEnterEvent in(QPointF(2, 2), QPointF(2, 2), QPointF(2, 2));
    QEvent out(QEvent::Leave);
    if (hover) QApplication::sendEvent(bar_, &in);
    else QApplication::sendEvent(bar_, &out);
    bar_->setSliderDown(pressed);
    scheduleQml();
}

QWidget* ItemPane::debugIcon(const QString& key) const { return const_cast<ItemPane*>(this)->ensureVisible(key); }

void ItemPane::showBackgroundMenu(const QPoint& globalPos, const QPoint& localPos) {
    const QList<BackgroundItem> items = desktop_->backgroundItems(containerKey_);
    if (items.isEmpty()) return;
    QList<MenuEntry> entries;
    QList<BackgroundItem> selectable;   // the selectable entries in the same order as the menu's Item numbering
    for (const BackgroundItem& item : items) {
        entries.append(item.entry);
        if (item.entry.kind == MenuEntry::Kind::Item) selectable.append(item);
    }
    desktop_->popupMenu(globalPos, entries, [this, selectable, pos = toLogical(localPos), pane = QPointer<ItemPane>(this)](int ref, const MenuEntry&) {
        if (pane && ref >= 0 && ref < selectable.size()) desktop_->triggerBackground(containerKey_, selectable[ref], pos, this->window());
    });
}
