#pragma once

#include <QMargins>
#include <QPixmap>
#include <QString>
#include <QVariantAnimation>
#include <QWidget>

class QGraphicsOpacityEffect;
class QTimer;

/// Täysruudun näkymä (spec/host-protocol.md luku 8): peittää koko kuoren, sisältö on moduulin määrittelemiä komponentteja.
/// Kirjautumisruutu, tervetuloruutu ja muut koko ruudun näkymät ovat tällaisia. Näkymä voi häivyttää itsensä sisään ja ulos,
/// sulkeutua itsestään tietyn ajan kuluttua tai klikkauksesta/näppäimestä.
class ScreenWidget : public QWidget {
    Q_OBJECT
public:
    struct Options {
        QString background = "wallpaper";   // wallpaper | väri (esim. black, #101020)
        int fadeIn = 0;                     // ms
        int hold = 0;                       // ms; > 0: sulkeutuu itsestään fadeIn + hold jälkeen
        int fadeOut = 0;                    // ms
        QString dismiss = "none";           // none | click | key | any
        QMargins margins;
        int spacing = -1;
    };

    ScreenWidget(QWidget* content, const Options& options, QWidget* parent);

    /// Käynnistää sisäänhäivytyksen ja ajastimen.
    void start();
    /// Sulkee näkymän (häivytys ulos, sitten poisto). `notify` = lähetä closed-signaali (muulle kuin moduulin omalle sulkemiselle).
    void closeScreen(const QString& reason, bool notify);
    /// Testaus: simuloi klikkauksen ("click") tai näppäimen ("key") noudattaen dismiss-asetusta. Palauttaa true, jos sulki.
    bool debugDismiss(const QString& kind);

signals:
    void closed(const QString& reason);   // "dismissed" tai "timeout"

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
