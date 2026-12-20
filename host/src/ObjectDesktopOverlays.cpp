#include "ObjectDesktopInternal.h"

QmlView* ObjectDesktop::createOverlay(const QString& target, const QVariantMap& data, const QSize& size) {
    ShellQml& store = ShellQml::instance();
    const QString src = store.source(target);
    if (src.isEmpty() || !shell_) return nullptr;
    QVariantMap initial = store.data(target);
    for (auto it = data.begin(); it != data.end(); ++it) initial.insert(it.key(), it.value());
    auto* view = new QmlView(nullptr, target, initial);
    store.watch(view, target);
    QString err;
    if (!view->load(src, &err)) {
        store.reportError(target, err);
        delete view;
        return nullptr;
    }
    view->setParent(shell_);
    view->setMinimumSize(0, 0);
    view->setBackground(Qt::transparent);
    view->setAttribute(Qt::WA_TransparentForMouseEvents);
    if (size.isValid()) {
        view->setResizeMode(QQuickWidget::SizeRootObjectToView);
        view->resize(size);
    } else {
        view->setResizeMode(QQuickWidget::SizeViewToRootObject);
        if (QQuickItem* root = view->rootObject()) view->resize(int(root->width()), int(root->height()));
    }
    view->show();
    view->raise();
    return view;
}

QmlView* ObjectDesktop::createGhost(const QString& iconUrl, const QString& name, int count, const QSize& size) {
    QVariantMap colors;
    for (const char* k : {"accent", "desktop_text", "panel_text"}) colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
    delete ghostView_;
    ghostView_ = createOverlay("dragghost", {{"icon", iconUrl}, {"name", name}, {"count", count}, {"colors", colors}, {"cellW", size.width()}, {"cellH", size.height()},
                                             {"iconSize", Theme::instance().metric("icon_size")}}, size);
    return ghostView_;
}

bool ObjectDesktop::showTooltip(const QString& text, const QPoint& globalPos) {
    if (!ShellQml::instance().has("tooltip")) return false;
    hideTooltip();
    QVariantMap colors;
    for (const char* k : {"panel_bg", "panel_text", "field_border"}) colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
    QmlView* v = createOverlay("tooltip", {{"text", text}, {"colors", colors}});
    if (!v) return false;
    tooltipView_ = v;
    // The position in the shell's coordinates: below the mouse, inside the screen; the height becomes exact after the text's layout
    auto place = [this, v, globalPos] {
        QWidget* sh = shell_;
        QPoint p = sh->mapFromGlobal(globalPos) + QPoint(14, 18);
        const int w = v->width(), h = v->height();
        if (p.x() + w > sh->width() - 4) p.setX(qMax(4, sh->width() - w - 4));
        if (p.y() + h > sh->height() - 4) p.setY(qMax(4, sh->mapFromGlobal(globalPos).y() - h - 8));
        v->move(p);
    };
    if (QQuickItem* root = v->rootObject()) {
        connect(root, &QQuickItem::widthChanged, v, place);
        connect(root, &QQuickItem::heightChanged, v, place);
    }
    place();
    QTimer::singleShot(10000, v, [this, v] { if (tooltipView_ == v) hideTooltip(); });   // a safeguard: the tooltip does not stay forever
    return true;
}

void ObjectDesktop::hideTooltip() {
    if (tooltipView_) { tooltipView_->hide(); tooltipView_->deleteLater(); tooltipView_ = nullptr; }
}

QmlView* ObjectDesktop::statusView(const QString& containerKey) const {
    FrameWindow* sub = windows_.value(containerKey);
    ContainerView* cv = sub ? sub->findChild<ContainerView*>() : nullptr;
    return cv ? cv->statusView() : nullptr;
}

QmlView* ObjectDesktop::nameDialogView() const { return nameDialog_ ? nameDialog_->findChild<QmlView*>() : nullptr; }

void ObjectDesktop::createWithPrompt(const Creatable& what, const QString& containerKey, const QPoint& pos, QWidget* dialogParent) {
    const QString newNameQml = ShellQml::instance().source("newname");
    if (!newNameQml.isEmpty()) {   // the module's QML question (non-modal open(): the host does not wait)
        if (nameDialog_) { nameDialog_->raise(); return; }
        QVariantMap colors;
        for (const char* k : {"panel_bg", "panel_text", "accent", "accent_hover", "field_border"}) colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
        QVariantMap data = ShellQml::instance().data("newname");
        data.insert("colors", colors);
        data.insert("title", uiFormat("item.new_title", {{"type", what.def.label}}));
        data.insert("label", uiText("item.name_label"));
        data.insert("ok", uiText("button.ok"));
        data.insert("cancel", uiText("button.cancel"));
        data.insert("text", QString());
        auto* view = new QmlView(nullptr, "newname", data);
        QString err;
        ShellQml::instance().watch(view, "newname");
        if (view->load(newNameQml, &err)) {
            auto* dlg = new QDialog(dialogParent, Qt::Dialog | Qt::FramelessWindowHint);
            dlg->setObjectName("newNameDialog");
            dlg->setAttribute(Qt::WA_DeleteOnClose);
            dlg->setModal(true);
            auto* lay = new QVBoxLayout(dlg);
            lay->setContentsMargins(0, 0, 0, 0);
            lay->addWidget(view);
            dlg->setFixedSize(420, 200);
            nameDialog_ = dlg;
            connect(view, &QmlView::qmlEvent, dlg, [this, dlg, what, containerKey, pos](const QString& name, const QJsonValue& value) {
                if (name != "answer") return;
                const QJsonObject o = value.toObject();
                const QString text = o.value("value").toString().trimmed();
                const bool ok = o.value("button").toString() == "ok" && !text.isEmpty();
                dlg->close();
                if (ok) sendCreateRequest(what.client, idForTarget(containerKey), what.def.id, text, pos);
            });
            dlg->open();
            if (dialogParent) dlg->move(Shell::dialogCenter(dialogParent) - dlg->rect().center());
            view->setFocus();
            QTimer::singleShot(0, view, [view] { if (QObject* f = view->findObject("field")) QMetaObject::invokeMethod(f, "forceActiveFocus"); });
            return;
        }
        ShellQml::instance().reportError("newname", err);
        delete view;
    }
    QInputDialog dlg(dialogParent);
    dlg.setWindowTitle(uiFormat("item.new_title", {{"type", what.def.label}}));
    dlg.setLabelText(uiText("item.name_label"));
    dlg.setOkButtonText(uiText("button.ok"));
    dlg.setCancelButtonText(uiText("button.cancel"));
    if (dlg.exec() != QDialog::Accepted) return;
    const QString name = dlg.textValue().trimmed();
    if (name.isEmpty()) return;
    sendCreateRequest(what.client, idForTarget(containerKey), what.def.id, name, pos);
}

void ObjectDesktop::sendCreateRequest(ClientConnection* client, const QString& parentId, const QString& type, const QString& name, const QPoint& pos) {
    client->send({{"event", "item_create_request"}, {"parent_id", parentId.isEmpty() ? Scene::rootKey() : parentId},
                  {"type", type}, {"name", name}, {"x", pos.x()}, {"y", pos.y()}});
}

ItemPane* ObjectDesktop::paneAt(const QPoint& globalPos) const {
    for (QWidget* w = QApplication::widgetAt(globalPos); w; w = w->parentWidget()) {
        if (auto* p = qobject_cast<ItemPane*>(w)) return p;
    }
    return nullptr;
}
