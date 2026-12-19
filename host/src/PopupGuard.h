#pragma once
// QML-ponnahdusikkunan (Qt::Popup) sulkeminen ja näppäimistö: Qt:n oma ponnahdustila ei aina toimi, kun isäntä on itse ikkunanhallinta (näppäimet menevät
// pääikkunalle eikä ulkopuolinen napsautus sulje ikkunaa). Suojaaja katsoo sovelluksen tapahtumia: ulkopuolinen hiiren painallus sulkee ikkunan (painallus
// ja vapautus nielaistaan, kuten Qt:n ponnahdusikkunassa) ja natiivit näppäimet välitetään QML:lle `host.keyPressed`-signaalina (QQuickWindow ei saa ponnahdusikkunassa aktiivista kohdistusta). Suojaaja poistuu ikkunan mukana.
#include <QObject>
#include <QPointer>

class QWidget;
class QEvent;

class PopupGuard : public QObject {
public:
    static void install(QWidget* popup);

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    explicit PopupGuard(QWidget* popup);
    bool belongsToPopup(QObject* o) const;

    QPointer<QWidget> popup_;
    bool eatRelease_ = false;
};
