#include "PopupGuard.h"

#include "QmlView.h"

#include <QApplication>
#include <QKeyEvent>
#include <QMouseEvent>
#include <QWidget>
#include <QWindow>

PopupGuard::PopupGuard(QWidget* popup) : QObject(popup), popup_(popup) { qApp->installEventFilter(this); }

void PopupGuard::install(QWidget* popup) { new PopupGuard(popup); }

bool PopupGuard::belongsToPopup(QObject* o) const {
    if (!popup_) return false;
    if (o == popup_) return true;
    if (auto* w = qobject_cast<QWidget*>(o)) return popup_->isAncestorOf(w);
    if (auto* win = qobject_cast<QWindow*>(o)) return win == popup_->windowHandle() || (popup_->windowHandle() && popup_->windowHandle()->isAncestorOf(win));
    return false;
}

bool PopupGuard::eventFilter(QObject* watched, QEvent* event) {
    if (!popup_ || !popup_->isVisible()) return false;
    switch (event->type()) {
    case QEvent::MouseButtonPress: {
        if (belongsToPopup(watched)) return false;
        auto* me = static_cast<QMouseEvent*>(event);
        if (popup_->frameGeometry().contains(me->globalPosition().toPoint())) return false;
        eatRelease_ = true;
        popup_->close();
        return true;
    }
    case QEvent::MouseButtonRelease:
        if (eatRelease_ && !belongsToPopup(watched)) { eatRelease_ = false; return true; }
        return false;
    case QEvent::ShortcutOverride:
    case QEvent::KeyPress:
    case QEvent::KeyRelease: {
        // Vain natiivit näppäimet (ikkunaan saapuvat); suoraan widgetille lähetetyt (testit) kulkevat QML:n omille Keys-käsittelijöille
        auto* win = qobject_cast<QWindow*>(watched);
        if (!win || !QByteArray(win->metaObject()->className()).contains("QWidgetWindow")) return false;
        if (event->type() == QEvent::ShortcutOverride) { event->accept(); return true; }   // pikanäppäimet eivät saa nielaista valikon näppäimiä
        if (event->type() == QEvent::KeyPress) {
            auto* ke = static_cast<QKeyEvent*>(event);
            if (auto* qv = qobject_cast<QmlView*>(popup_.data())) qv->injectKey(ke->key(), ke->text(), int(ke->modifiers()));
        }
        return true;
    }
    default:
        return false;
    }
}
