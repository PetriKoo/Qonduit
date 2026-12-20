#include "Screens.h"

#include "Shell.h"
#include "Theme.h"

#include <QGraphicsOpacityEffect>
#include <QKeyEvent>
#include <QMouseEvent>
#include <QPainter>
#include <QTimer>
#include <QVBoxLayout>

ScreenWidget::ScreenWidget(QWidget* content, const Options& options, QWidget* parent) : QWidget(parent), options_(options) {
    setFocusPolicy(Qt::StrongFocus);
    setAutoFillBackground(false);
    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(0, 0, 0, 0);
    lay->addWidget(content);
    if (content->layout()) {
        content->layout()->setContentsMargins(options.margins);
        if (options.spacing >= 0) content->layout()->setSpacing(options.spacing);
    }
    // The wallpaper is redrawn when the theme changes
    connect(&Theme::instance(), &Theme::changed, this, [this] { background_ = QPixmap(); update(); });

    // Fading for the whole view (children too) with an opacity effect
    effect_ = new QGraphicsOpacityEffect(this);
    effect_->setOpacity(options.fadeIn > 0 ? 0.0 : 1.0);
    if (options.fadeIn > 0 || options.fadeOut > 0) setGraphicsEffect(effect_);
    connect(&anim_, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) { effect_->setOpacity(v.toReal()); });
}

void ScreenWidget::start() {
    show();
    raise();
    setFocus();
    if (options_.fadeIn > 0) {
        anim_.setDuration(options_.fadeIn);
        anim_.setStartValue(0.0);
        anim_.setEndValue(1.0);
        anim_.start();
    }
    if (options_.hold > 0) {
        holdTimer_ = new QTimer(this);
        holdTimer_->setSingleShot(true);
        connect(holdTimer_, &QTimer::timeout, this, [this] { closeScreen("timeout", true); });
        holdTimer_->start(options_.fadeIn + options_.hold);
    }
}

void ScreenWidget::closeScreen(const QString& reason, bool notify) {
    if (closing_) return;
    closing_ = true;
    if (holdTimer_) holdTimer_->stop();
    auto finish = [this, reason, notify] {
        hide();
        if (notify) emit closed(reason);
        deleteLater();
    };
    if (options_.fadeOut > 0 && graphicsEffect()) {
        anim_.stop();
        anim_.disconnect(this);
        connect(&anim_, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) { effect_->setOpacity(v.toReal()); });
        connect(&anim_, &QVariantAnimation::finished, this, finish);
        anim_.setDuration(options_.fadeOut);
        anim_.setStartValue(effect_->opacity());
        anim_.setEndValue(0.0);
        anim_.start();
    } else {
        finish();
    }
}

bool ScreenWidget::debugDismiss(const QString& kind) {
    const bool ok = (kind == "click" && (options_.dismiss == "click" || options_.dismiss == "any"))
                    || (kind == "key" && (options_.dismiss == "key" || options_.dismiss == "any"));
    if (ok) closeScreen("dismissed", true);
    return ok;
}

void ScreenWidget::mousePressEvent(QMouseEvent* e) {
    if (options_.dismiss == "click" || options_.dismiss == "any") closeScreen("dismissed", true);
    else QWidget::mousePressEvent(e);
}

void ScreenWidget::keyPressEvent(QKeyEvent* e) {
    if (options_.dismiss == "key" || options_.dismiss == "any") closeScreen("dismissed", true);
    else QWidget::keyPressEvent(e);
}

void ScreenWidget::paintEvent(QPaintEvent*) {
    QPainter p(this);
    if (options_.background == "wallpaper") {
        if (background_.size() != size()) background_ = makeWallpaper(size());
        p.drawPixmap(0, 0, background_);
    } else {
        const QColor c(options_.background);
        p.fillRect(rect(), c.isValid() ? c : QColor(Qt::black));
    }
}
