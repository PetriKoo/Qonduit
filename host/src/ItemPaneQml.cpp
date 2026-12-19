#include "ItemPaneInternal.h"

// --- QML-piirto (iconpane.qml) --------------------------------------------------------------------

void ItemPane::applyQml() {
    const bool want = !desktop_->iconPaneQml().isEmpty();
    if (want && !qml_) {
        auto* view = new QmlView(nullptr, "iconpane", {});
        ShellQml::instance().watch(view, "iconpane");
        lastVisibleSig_.clear();
        pushQml(view);   // tila on valmiina ennen kuin QML luodaan: ensimmäinen arviointi ei näe puuttuvia arvoja
        QString err;
        if (!view->load(desktop_->iconPaneQml(), &err)) {
            ShellQml::instance().reportError("iconpane", err);
            delete view;
            return;
        }
        view->setParent(this);
        view->setMinimumSize(0, 0);
        view->setBackground(Qt::transparent);
        view->setAttribute(Qt::WA_TransparentForMouseEvents);   // syötteet käsittelevät paneeli ja ikonien widgetit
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

// Antaa QML:lle paneelin tilan: näkyvät ikonit (key, x, y, name, icon = data-URL), valinta, raahaus, valintakehys, pudotustila ja teeman mitat
void ItemPane::pushQml(QmlView* target) {
    QmlView* view = target ? target : qml_;
    if (!view) return;
    flushLayout();
    const Theme& t = Theme::instance();
    const int ch = cellH();
    QVariantMap values;
    // Ikonilista rakennetaan uudelleen vain, kun näkyvä joukko, nimet tai kuvat muuttuvat; vieritys, valinta ja korostukset ovat erillisiä arvoja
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
        sig += slot.key + "|" + item->name + "|" + QString::number(pm.cacheKey()) + "|" + QString::number(slot.pos.x()) + "," + QString::number(slot.pos.y()) + ";";   // paikka mukana: siirto ilman nimen tai kuvan muutosta päivittää näkymän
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
    {   // vierityspalkki: Qt-palkki hoitaa syötteen, QML piirtää sen tämän geometrian mukaan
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
    // Moduulin lisätiedot (set_shell_qml data) yhdistetään mukaan
    const QVariantMap extra = desktop_->iconPaneData();
    for (auto it = extra.begin(); it != extra.end(); ++it) if (!values.contains(it.key())) values.insert(it.key(), it.value());
    view->mergeData(values);
}
