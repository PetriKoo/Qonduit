#include "ShellInternal.h"

// --- Splash ------------------------------------------------------------------------------------

Splash::Splash(const QPixmap& image, int fadeInMs, int holdMs, int fadeOutMs, QWidget* parent)
    : QWidget(parent), image_(image) {
    setFocusPolicy(Qt::StrongFocus);
    setAutoFillBackground(false);
    const qreal total = fadeInMs + holdMs + fadeOutMs;
    anim_.setDuration(int(total));
    anim_.setStartValue(0.0);
    anim_.setEndValue(1.0);
    anim_.setKeyValueAt(0.0, 0.0);
    anim_.setKeyValueAt(fadeInMs / total, 1.0);
    anim_.setKeyValueAt((fadeInMs + holdMs) / total, 1.0);
    anim_.setKeyValueAt(1.0, 0.0);
    connect(&anim_, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) {
        opacity_ = v.toReal();
        update();
    });
    connect(&anim_, &QVariantAnimation::finished, this, &Splash::finish);
}

void Splash::start() {
    raise();
    setFocus();
    anim_.start();
}

void Splash::finish() {
    if (done_) return;
    done_ = true;
    anim_.stop();
    hide();
    emit finished();
}

void Splash::paintEvent(QPaintEvent*) {
    QPainter p(this);
    p.fillRect(rect(), Theme::instance().color("splash_bg"));
    if (image_.isNull()) return;
    p.setRenderHint(QPainter::SmoothPixmapTransform);
    p.setOpacity(opacity_);
    const QPixmap scaled = image_.scaled(int(width() * 0.5), int(height() * 0.6), Qt::KeepAspectRatio, Qt::SmoothTransformation);
    p.drawPixmap((width() - scaled.width()) / 2, (height() - scaled.height()) / 2, scaled);
}

void Splash::mousePressEvent(QMouseEvent*) { finish(); }

void Splash::keyPressEvent(QKeyEvent*) { finish(); }
