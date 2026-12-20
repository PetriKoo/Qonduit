#include "ItemPaneInternal.h"

// --- QML-piirto (iconpane.qml) --------------------------------------------------------------------

void ItemPane::applyQml() {
    const bool want = !desktop_->iconPaneQml().isEmpty();
    if (want && !qml_) {
        auto* view = new QmlView(nullptr, "iconpane", {});
        ShellQml::instance().watch(view, "iconpane");
        lastVisibleSig_.clear();
        pushQml(view);   // the state is ready before the QML is created: the first evaluation does not see missing values
        QString err;
        if (!view->load(desktop_->iconPaneQml(), &err)) {
            ShellQml::instance().reportError("iconpane", err);
            delete view;
            return;
        }
        view->setParent(this);
        view->setMinimumSize(0, 0);
        view->setBackground(Qt::transparent);
        view->setAttribute(Qt::WA_TransparentForMouseEvents);   // the pane and the icons' widgets handle the input
        view->setGeometry(rect());
        view->lower();
        view->show();
        qml_ = view;
        static_cast<PaneScrollBar*>(bar_)->invisiblePaint = true;
        bar_->update();
        lastVisibleSig_.clear();
        scheduleQml();
        for (IconWidget* i : std::as_const(icons_)) i->update();
    } else if (!want && qml_) {
        delete qml_;
        qml_ = nullptr;
        static_cast<PaneScrollBar*>(bar_)->invisiblePaint = false;
        bar_->update();
        for (IconWidget* i : std::as_const(icons_)) i->update();
        update();
    } else if (want && qml_ && qmlSource_ != desktop_->iconPaneQml()) {
        QString err;
        if (qml_->load(desktop_->iconPaneQml(), &err)) { lastVisibleSig_.clear(); scheduleQml(); }
        else ShellQml::instance().reportError("iconpane", err);
    }
    qmlSource_ = qml_ ? desktop_->iconPaneQml() : QString();
}

void ItemPane::scheduleQml() {
    if (qml_ && qmlTimer_ && !qmlTimer_->isActive()) qmlTimer_->start();
}

void ItemPane::setFileHover(const QString& key, bool on) {
    if (on) fileHoverKey_ = key;
    else if (fileHoverKey_ == key) fileHoverKey_.clear();
    scheduleQml();
}

// Gives the QML the pane's state: the visible icons (key, x, y, name, icon = data URL), selection, dragging, the selection band, the drop state and the theme's dimensions
void ItemPane::pushQml(QmlView* target) {
    QmlView* view = target ? target : qml_;
    if (!view) return;
    flushLayout();
    const Theme& t = Theme::instance();
    const int ch = cellH();
    QVariantMap values;
    // The icon list is rebuilt only when the visible set, the names or the images change; scrolling, selection and highlights are separate values
    QVariantList items;
    QString sig;
    const int top = scrollY_ - ch, bottom = scrollY_ + height() + ch;
    Scene* scene = desktop_->scene();
    for (const Slot& slot : std::as_const(slots_)) {
        if (slot.pos.y() > bottom || slot.pos.y() + ch < top) continue;
        const SceneItem* item = scene->find(slot.key);
        if (!item) continue;
        const QPixmap pm = desktop_->iconPixmap(*item, onDark_);
        const QString url = desktop_->iconDataUrl(*item, onDark_);
        items.append(QVariantMap{{"key", slot.key}, {"x", slot.pos.x()}, {"y", slot.pos.y()}, {"name", item->name}, {"icon", url}});
        sig += slot.key + "|" + item->name + "|" + QString::number(pm.cacheKey()) + "|" + QString::number(slot.pos.x()) + "," + QString::number(slot.pos.y()) + ";";   // the position included: moving without a change of name or image updates the view
    }
    if (sig != lastVisibleSig_) {
        lastVisibleSig_ = sig;
        values.insert("items", items);
        values.insert("itemsNonce", ++itemsNonce_);
    }
    QVariantMap selected;
    for (const QString& k : std::as_const(selection_)) selected.insert(k, true);
    QVariantMap colors;
    for (const char* k : {"accent", "drop_accept", "drop_deny", "desktop_text", "panel_text"}) colors.insert(k, t.color(k).name(QColor::HexArgb));
    const QRect band = bandRect_.normalized();
    values.insert("selected", selected);
    values.insert("dragActive", dragActive_);
    values.insert("fileHover", fileHoverKey_);
    values.insert("scrollY", scrollY_);
    {   // the scroll bar: the Qt bar handles the input, the QML draws it by this geometry
        auto* pb = static_cast<PaneScrollBar*>(bar_);
        const int track = qMax(1, bar_->height());
        const int range = bar_->maximum(), page = bar_->pageStep();
        const int thumbH = range > 0 ? qBound(24, int(double(track) * page / (range + page)), track) : track;
        const int thumbY = range > 0 ? int(double(track - thumbH) * bar_->value() / range) : 0;
        values.insert("scrollbar", QVariantMap{{"visible", bar_->isVisible()}, {"x", bar_->x()}, {"w", bar_->width()}, {"h", track}, {"thumbY", thumbY},
                                               {"thumbH", thumbH}, {"hover", pb->hovered()}, {"pressed", bar_->isSliderDown()}});
    }
    values.insert("band", QVariantMap{{"active", bandActive_}, {"x", band.x()}, {"y", band.y()}, {"w", band.width()}, {"h", band.height()}});
    values.insert("dropState", dropState_ == DropState::Accept ? "accept" : dropState_ == DropState::Deny ? "deny" : "none");
    values.insert("isRoot", containerKey_ == Scene::rootKey());
    values.insert("onDark", onDark_);
    values.insert("colors", colors);
    values.insert("cellW", cellW());
    values.insert("cellH", ch);
    values.insert("iconSize", iconSize());
    // The module's extra data (set_shell_qml data) is merged in
    const QVariantMap extra = desktop_->iconPaneData();
    for (auto it = extra.begin(); it != extra.end(); ++it) if (!values.contains(it.key())) values.insert(it.key(), it.value());
    view->mergeData(values);
}
