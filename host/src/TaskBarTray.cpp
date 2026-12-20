#include "ShellInternal.h"

namespace {
// The fallback bar's notification area button: left = Activate, middle = SecondaryActivate, right = the menu (contextMenuPolicy), wheel = Scroll
class TrayButton : public QToolButton {
public:
    TrayButton(int id, std::function<void(int, const QString&, const QPoint&, int)> emitFn, QWidget* parent)
        : QToolButton(parent), id_(id), emit_(std::move(emitFn)) {
        setAutoRaise(true);
        setIconSize(QSize(20, 20));
        setFixedSize(28, 28);
    }

protected:
    void mouseReleaseEvent(QMouseEvent* e) override {
        const QPoint global = mapToGlobal(QPoint(0, height()));
        if (e->button() == Qt::LeftButton && rect().contains(e->pos())) emit_(id_, "left", global, 0);
        else if (e->button() == Qt::MiddleButton) emit_(id_, "middle", global, 0);
        else if (e->button() == Qt::RightButton) emit_(id_, "right", global, 0);
        e->accept();
    }
    void wheelEvent(QWheelEvent* e) override {
        const QPoint global = mapToGlobal(QPoint(0, height()));
        if (e->angleDelta().y()) emit_(id_, "scroll", global, e->angleDelta().y());
        if (e->angleDelta().x()) emit_(id_, "hscroll", global, e->angleDelta().x());
        e->accept();
    }

private:
    int id_;
    std::function<void(int, const QString&, const QPoint&, int)> emit_;
};
}  // namespace

void TaskBar::rebuildTrayButtons() {
    auto* lay = static_cast<QHBoxLayout*>(trayBox_->layout());
    while (QLayoutItem* item = lay->takeAt(0)) {
        delete item->widget();
        delete item;
    }
    for (const QVariant& v : std::as_const(trayModel_)) {
        const QVariantMap m = v.toMap();
        auto* b = new TrayButton(m.value("id").toInt(), [this](int id, const QString& button, const QPoint& pos, int delta) { emit trayRequested(id, button, pos, delta); }, trayBox_);
        const QString url = m.value("icon").toString();
        QPixmap pm;
        if (url.startsWith("data:image/png;base64,")) pm.loadFromData(QByteArray::fromBase64(url.mid(22).toLatin1()), "PNG");
        if (!pm.isNull()) b->setIcon(QIcon(pm));
        else b->setText(m.value("title").toString().left(1).toUpper());
        b->setToolTip(m.value("tip").toString());
        lay->addWidget(b);
    }
    trayBox_->setVisible(!qml_ && !trayModel_.isEmpty());
}


void TaskBar::setTray(const QVariantList& model) {
    trayModel_ = model;
    pushTray();
    rebuildTrayButtons();
}

// For the QML: StatusNotifier icons and XEmbed places (embed: true; the QML tells the place with the trayGeometry event, the host puts the X window on top of it)
void TaskBar::pushTray() {
    if (!qml_) return;
    QVariantList all = trayModel_;
    for (auto it = embeds_.constBegin(); it != embeds_.constEnd(); ++it)
        all.append(QVariantMap{{"id", double(it.key())}, {"embed", true}, {"title", embedTitles_.value(it.key())}, {"tip", embedTitles_.value(it.key())},
                               {"icon", QString()}, {"status", "Active"}, {"hasMenu", false}});
    qml_->mergeData({{"tray", all}, {"trayNonce", ++trayNonce_}});
}

namespace {
// The embedding area for an ARGB icon: the program's window is its child (the mouse works) but redirected, so its content with alpha is drawn here against the bar's background
class TrayEmbed : public QWidget {
public:
    using QWidget::QWidget;
    void setImage(const QImage& img) { img_ = img; update(); }

protected:
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        QColor bg = Theme::instance().color("taskbar_bg");
        bg.setAlpha(255);
        p.fillRect(rect(), bg);
        if (!img_.isNull()) {
            p.setRenderHint(QPainter::SmoothPixmapTransform);
            p.drawImage(rect(), img_);
        }
    }

private:
    QImage img_;
};
}  // namespace

QWidget* TaskBar::addEmbed(quint32 icon, const QString& title, bool argb) {
    if (QWidget* w = embeds_.value(icon)) return w;
    QWidget* w = argb ? static_cast<QWidget*>(new TrayEmbed(this)) : new QWidget(this);
    w->setAttribute(Qt::WA_NativeWindow);
    w->setFixedSize(24, 24);
    w->hide();   // shown when the QML has told the place
    w->winId();
    embeds_.insert(icon, w);
    embedTitles_.insert(icon, title);
    pushTray();
    return w;
}

void TaskBar::setEmbedImage(quint32 icon, const QImage& image) {
    if (auto* w = dynamic_cast<TrayEmbed*>(embeds_.value(icon).data())) w->setImage(image);
}

void TaskBar::removeEmbed(quint32 icon) {
    if (QWidget* w = embeds_.take(icon)) w->deleteLater();
    embedTitles_.remove(icon);
    pushTray();
}

void TaskBar::setEmbedGeometry(quint32 icon, const QRect& rect) {
    QWidget* w = embeds_.value(icon);
    if (!w) return;
    w->move(rect.x() + (rect.width() - w->width()) / 2, rect.y() + (rect.height() - w->height()) / 2);
    if (qml_) qml_->lower();   // the embedded X window must be above the QML view (native sibling windows)
    w->show();
    w->raise();
}
