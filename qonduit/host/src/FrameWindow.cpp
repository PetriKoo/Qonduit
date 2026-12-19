#include "FrameWindow.h"

#include "Shell.h"

#include <QShowEvent>
#include <QVBoxLayout>
#include <QWindow>

FrameWindow::FrameWindow(FrameRegistry* registry) : QWidget(nullptr, Qt::Window | Qt::FramelessWindowHint | Qt::X11BypassWindowManagerHint), reg_(registry) {
    setAttribute(Qt::WA_DeleteOnClose);
    setAttribute(Qt::WA_QuitOnClose, false);
    setAttribute(Qt::WA_ShowWithoutActivating);   // kohdistuksen antaa rekisteri
    QWidget::setWindowTitle("qonduit-frame");
    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(0, 0, 0, 0);
    lay->setSpacing(0);
    reg_->add(this);
}

void FrameWindow::setContent(QWidget* content) {
    content_ = content;
    layout()->addWidget(content);
}

void FrameWindow::setWindowTitle(const QString& title) {
    if (title == title_) return;
    title_ = title;
    emit windowTitleChanged(title);
}

QPoint FrameWindow::origin() const {
    QWidget* vp = reg_ ? reg_->viewport() : nullptr;
    return vp ? vp->mapToGlobal(QPoint(0, 0)) : QPoint(0, 0);
}

void FrameWindow::showMinimized() {
    if (minimized_) return;
    minimized_ = true;
    emit windowStateChanged(Qt::WindowNoState, Qt::WindowMinimized);   // ennen piilotusta: piilotus aktivoi toisen ikkunan
    hide();
}

void FrameWindow::showNormal() {
    if (!minimized_) return;
    minimized_ = false;
    emit windowStateChanged(Qt::WindowMinimized, Qt::WindowNoState);
}

bool FrameWindow::isActiveFrame() const { return reg_ && reg_->active() == this; }

void FrameWindow::showEvent(QShowEvent* e) {
    QWidget::showEvent(e);
    if (minimized_) {   // show() palauttaa pienennetyn ikkunan
        minimized_ = false;
        emit windowStateChanged(Qt::WindowMinimized, Qt::WindowNoState);
    }
}

void FrameWindow::hideEvent(QHideEvent* e) {
    QWidget::hideEvent(e);
    if (reg_) reg_->noteHidden(this);
}

// --- FrameRegistry -----------------------------------------------------------------------------

FrameRegistry::FrameRegistry(Desktop* desktop, QObject* parent) : QObject(parent), desktop_(desktop) {}

QWidget* FrameRegistry::viewport() const { return desktop_ ? desktop_->viewport() : nullptr; }

QList<FrameWindow*> FrameRegistry::frames() const {
    QList<FrameWindow*> out;
    for (const QPointer<FrameWindow>& f : frames_) if (f) out << f.data();
    return out;
}

void FrameRegistry::add(FrameWindow* frame) {
    frame->setProperty("pk_seq", nextSeq_++);
    frames_.append(frame);
    connect(frame, &QObject::destroyed, this, [this, frame] { remove(frame); });
    emit listChanged();
}

void FrameRegistry::remove(FrameWindow* frame) {
    const bool wasActive = active_ == frame;
    frames_.removeAll(frame);
    mru_.removeAll(frame);
    frames_.removeAll(QPointer<FrameWindow>());
    mru_.removeAll(QPointer<FrameWindow>());
    if (wasActive) {
        active_.clear();
        activateNext();
    }
    emit listChanged();
}

void FrameRegistry::activate(FrameWindow* frame) {
    if (frame && !frames_.contains(frame)) return;
    if (frame) {
        mru_.removeAll(frame);
        mru_.prepend(frame);
        frame->raise();
        raiseAbove(frame);
        emit raised();
        if (!frame->property("pk_foreign").toBool()) {   // Qonduitin oma ikkuna: näppäimistökohdistus Qt:lle (ohjelman ikkunalle sen antaa ikkunanhallinta)
            if (QWindow* w = frame->windowHandle()) w->requestActivate();
        }
    }
    else if (desktop_) {   // ei aktiivista ikkunaa: kuori saa kohdistuksen
        if (QWindow* w = desktop_->window()->windowHandle()) w->requestActivate();
    }
    if (active_ == frame) return;
    active_ = frame;
    emit activated(frame);
}

// Aktiivinen ikkuna piilotettiin tai suljettiin: seuraavaksi viimeksi käytetty näkyvä ikkuna (MDI-alueen toiminta)
void FrameRegistry::noteHidden(FrameWindow* frame) {
    if (active_ != frame) return;
    active_.clear();
    activateNext();
}

void FrameRegistry::activateNext() {
    for (const QPointer<FrameWindow>& f : std::as_const(mru_)) {
        if (!f || !f->isVisible() || f->isMinimized() || f->property("pk_ws_hidden").toBool()) continue;
        activate(f);
        return;
    }
    emit activated(nullptr);
}

void FrameRegistry::raiseAbove(FrameWindow* top) {
    for (const QPointer<FrameWindow>& f : std::as_const(frames_)) {
        if (f && f != top && f->property("pk_above").toBool() && f->isVisible()) f->raise();
    }
    if (top && top->property("pk_above").toBool() && top->isVisible()) top->raise();
}
