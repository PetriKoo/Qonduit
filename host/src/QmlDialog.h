#pragma once

#include <QDialog>
#include <QPointer>
#include <QVariantMap>

class QmlView;

/// Isännän oma viesti- tai kysymysikkuna moduulin QML:nä (target dialog; spec/qml/dialog.qml): kehyksetön, ei-modaali ikkuna, joka vastaa tapahtumalla `answer {button, value}`.
/// Käytetään isännän `message_box`- ja `prompt`-komennoissa; ilman QML:ää käytetään QMessageBoxia ja QInputDialogia.
class QmlDialog : public QDialog {
    Q_OBJECT
public:
    /// Luo ikkunan (näyttämättä sitä); null, jos target-QML:ää ei ole tai se ei lataudu.
    static QmlDialog* create(const QString& target, const QVariantMap& data, const QSize& size, QWidget* parent);
    /// Viimeksi luotu (testaus).
    static QmlView* lastView();

    QmlView* view() const { return view_; }
    bool answeredAlready() const { return answered_; }
    /// Vastaa ohjelmallisesti (testikomennot): sulkee ikkunan.
    void answer(const QString& button, const QString& value);
    const QString& cancelId() const { return cancelId_; }

signals:
    /// Käyttäjä vastasi (painike, kentän teksti).
    void answered(const QString& button, const QString& value);

protected:
    void showEvent(QShowEvent* e) override;

private:
    explicit QmlDialog(QWidget* parent);
    QmlView* view_ = nullptr;
    bool answered_ = false;
    QString cancelId_;
};
