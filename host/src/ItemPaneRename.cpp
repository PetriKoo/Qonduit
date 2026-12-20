#include "ItemPaneInternal.h"
#include "FrameWindow.h"

QString ItemPane::renamingKey() const {
    return renameEdit_ && !renameEdit_->property("done").toBool() ? renameKey_ : QString();
}

QmlView* ItemPane::renameView() const { return qobject_cast<QmlView*>(renameEdit_.data()); }

// An editor over the icon's name. Confirming sends a request to the module; the name changes only when the module confirms it.
// The look is QML sent by the module (target rename, protocol 13.6); without it a QLineEdit is used.
QWidget* ItemPane::beginRename(const QString& key) {
    ensureVisible(key);
    IconWidget* icon = icons_.value(key);
    const SceneItem* item = desktop_->scene()->find(key);
    if (!icon || !item) return nullptr;
    if (Shell* sh = desktop_->shell()) sh->frames()->activate(qobject_cast<FrameWindow*>(window()));   // the editor's window is active (the QML field gets the keys)
    if (renameEdit_) {   // an earlier editor is closed without confirming, so losing its focus does not take the focus from the new one
        renameEdit_->setProperty("done", true);
        renameEdit_->hide();
        renameEdit_->deleteLater();
    }
    const int textY = 8 + iconSize() + 2;
    const int w = qMax(cellW(), 110);
    const QRect geom(icon->x() + (icon->width() - w) / 2, icon->y() + textY, w, 26);
    renameKey_ = key;
    // The field's state is read before it is removed; confirming either with Enter or when the focus leaves, Esc cancels
    auto finish = [this, key](QWidget* editor, const QString& rawText, bool commit) {
        if (editor->property("done").toBool()) return;
        editor->setProperty("done", true);
        const QString text = rawText.trimmed();
        const SceneItem* it = desktop_->scene()->find(key);
        if (commit && it && !text.isEmpty() && text != it->name) desktop_->requestRename(key, text);
        editor->hide();
        editor->deleteLater();
        if (auto* i = icons_.value(key)) i->setFocus();
    };
    if (!desktop_->renameQml().isEmpty()) {
        QVariantMap colors;
        for (const char* k : {"field_bg", "field_bg_focus", "field_border", "accent", "text", "desktop_text", "error"})
            colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
        QVariantMap data = desktop_->renameData();
        data.insert("colors", colors);
        data.insert("text", item->name);
        data.insert("maxLength", 128);
        auto* view = new QmlView(nullptr, "rename", data);
        ShellQml::instance().watch(view, "rename");
        QString err;
        if (view->load(desktop_->renameQml(), &err)) {
            view->setParent(this);
            view->setMinimumSize(0, 0);
            view->setGeometry(geom);
            QColor base = Theme::instance().color("card_bg");   // translucent QML colors are drawn on top of this
            base.setAlpha(255);
            view->setBackground(base);
            renameEdit_ = view;
            // Losing the focus confirms (as in a QLineEdit); the QML's own confirm and cancel come as events
            view->installEventFilter(new RenameFocusFilter(view, [view, finish](const QString& text) { finish(view, text, true); }));
            connect(view, &QmlView::qmlEvent, view, [view, finish](const QString& name, const QJsonValue& value) {
                if (name == "commit") finish(view, value.toObject().value("text").toString(), true);
                else if (name == "cancel") finish(view, QString(), false);
            });
            view->show();
            view->raise();
            view->setFocus();
            QTimer::singleShot(0, view, [view] {   // the window becoming visible can reset the focus
                if (view->property("done").toBool()) return;
                view->setFocus();
                if (QObject* f = view->findObject("field")) QMetaObject::invokeMethod(f, "forceActiveFocus");
            });
            return view;
        }
        ShellQml::instance().reportError("rename", err);
        delete view;
    }
    auto* edit = new QLineEdit(item->name, this);
    renameEdit_ = edit;
    edit->setGeometry(geom);
    edit->setAlignment(Qt::AlignCenter);
    edit->setMaxLength(128);
    edit->selectAll();
    edit->show();
    edit->setFocus();
    edit->raise();
    connect(edit, &QLineEdit::editingFinished, edit, [finish, edit] { if (!edit->hasFocus()) finish(edit, edit->text(), true); });
    edit->installEventFilter(new RenameKeyFilter(edit, [finish, edit](bool commit) { finish(edit, edit->text(), commit); }));
    return edit;
}
