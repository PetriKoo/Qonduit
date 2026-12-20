#pragma once

#include <QMargins>
#include <QPixmap>
#include <QString>
#include <QVariantAnimation>
#include <QWidget>

class QGraphicsOpacityEffect;
class QTimer;

/// A full-screen view (protocol.md chapter 8): covers the whole shell, the content is components defined by the module.
/// The login screen, the welcome screen and other full-screen views are like this. The view can fade itself in and out,
/// close by itself after a given time or on a click/key.
class ScreenWidget : public QWidget {
    Q_OBJECT
public:
    struct Options {
        QString background = "wallpaper";   // wallpaper | a color (e.g. black, #101020)
        int fadeIn = 0;                     // ms
        int hold = 0;                       // ms; > 0: closes by itself after fadeIn + hold
        int fadeOut = 0;                    // ms
        QString dismiss = "none";           // none | click | key | any
        QMargins margins;
        int spacing = -1;
    };

    ScreenWidget(QWidget* content, const Options& options, QWidget* parent);

    /// Starts the fade-in and the timer.
    void start();
    /// Closes the view (fade out, then removal). `notify` = send the closed signal (for anything but the module's own closing).
    void closeScreen(const QString& reason, bool notify);
    /// Testing: simulates a click ("click") or a key ("key") following the dismiss setting. Returns true if it closed.
    bool debugDismiss(const QString& kind);

signals:
    void closed(const QString& reason);   // "dismissed" or "timeout"

protected:
    void paintEvent(QPaintEvent*) override;
    void mousePressEvent(QMouseEvent*) override;
    void keyPressEvent(QKeyEvent*) override;

private:
    Options options_;
    QPixmap background_;
    QGraphicsOpacityEffect* effect_ = nullptr;
    QVariantAnimation anim_;
    QTimer* holdTimer_ = nullptr;
    bool closing_ = false;
};
