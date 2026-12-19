#pragma once

#include <QJsonObject>
#include <QJsonValue>
#include <QPointer>
#include <QColor>
#include <QQuickWidget>
#include <QString>
#include <QVariantMap>

class ManagedWindow;
class QmlBridge;

/// QML-komponentti (protokolla luku 13): moduulin lähettämä QML-teksti ajetaan rajatussa moottorissa (sallitut importit, ei
/// verkkoa eikä tiedostoja, ei dynaamista koodin lataamista). Moduuli ja QML keskustelevat vain `host`-oliolla: `host.data`
/// (moduulin asettamat arvot, sitova) ja `host.send(nimi, arvo)` (tapahtuma moduulille).
class QmlView : public QQuickWidget {
    Q_OBJECT
public:
    QmlView(ManagedWindow* window, const QString& id, const QVariantMap& initialData);

signals:
    /// QML:n `host.send(nimi, arvo)` myös isännän omalle koodille (esim. sammutusvahvistus), ikkunaan sidotun tapahtuman lisäksi.
    void qmlEvent(const QString& name, const QJsonValue& value);
    /// QML:n ajonaikainen virhe tai varoitus (enintään 20 kertaa näkymää kohden).
    void runtimeError(const QString& message);

public:
    /// Lataa (tai korvaa) QML-lähdekoodin. Virheessä aiempi sisältö jää ennalleen ja `error` kertoo syyn.
    bool load(const QString& source, QString* error);

    /// Moduulin asetukset: `data` (yhdistää), `data.<avain>` (yksi arvo; null poistaa) ja `source` (korvaa QML:n).
    bool setProperty(const QString& property, const QJsonValue& value, QString* error);

    /// Isännän oma koodi päivittää `host.data`-arvoja (kuten moduulin `data`-asetus); null poistaa avaimen.
    void mergeData(const QVariantMap& values);

    /// Taustaväri, joka näkyy ennen QML:n omaa sisältöä (oletus ikkunan väri).
    void setBackground(const QColor& color) { setClearColor(color); }

    /// Näppäimen välitys QML:lle `host`-olion `keyPressed(key, text, modifiers)`-signaalina (ponnahdusikkunat, joille Qt ei anna näppäinkohdistusta ikkunanhallintana toimiessa).
    void injectKey(int key, const QString& text, int modifiers);

    /// Testaus: juuriolion (object tyhjä) tai objectName-nimisen kohteen ominaisuus; null = kohdetta ei löydy.
    QObject* findObject(const QString& objectName) const;
    QVariant rootProperty(const QString& name) const;

    /// Tarkistaa QML-tekstin staattisesti (koko, importit, kielletyt tunnisteet); palauttaa virheen tai tyhjän.
    static QString validate(const QString& source);

private:
    QPointer<ManagedWindow> window_;
    QString id_;
    QmlBridge* bridge_;
    int generation_ = 0;
};
