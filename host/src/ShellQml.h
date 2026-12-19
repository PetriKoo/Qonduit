#pragma once

#include <QHash>
#include <QJsonValue>
#include <QList>
#include <QObject>
#include <QPointer>
#include <QString>
#include <QStringList>
#include <QVariantMap>

class QmlView;

/// Moduulien lähettämät isännän omien näkymien QML:t (`set_shell_qml`, protokolla 13.6): tehtäväpalkki, valikot, ikkunakehys, ikonipaneeli ja dialogit.
/// Kerros per moduuli (kuten teema ja kielipaketti): voimassa on uusimman lähteen asettaneen moduulin QML, ja kun se katoaa, edellinen palaa; `data`
/// yhdistyy alimmasta ylimpään. Kun kohteella ei ole lähdettä, isäntä käyttää omaa varavaihtoehtoaan. QML:n virheet välitetään lähteen asettaneelle moduulille.
class ShellQml : public QObject {
    Q_OBJECT
public:
    static ShellQml& instance();
    static const QStringList& targets();

    /// Asettaa kohteen QML:n ja/tai datan moduulin kerrokseen. Palauttaa virheen tekstin tai tyhjän.
    QString set(QObject* owner, const QString& target, const QJsonValue& source, const QJsonValue& data);
    /// Moduuli katosi: sen kerrokset poistuvat.
    void remove(QObject* owner);

    /// Kohteen voimassa olevan QML:n asettanut moduuli (null, jos kohteella ei ole lähdettä).
    QObject* owner(const QString& target) const { return sourceOwner(target); }
    QString source(const QString& target) const;
    QVariantMap data(const QString& target) const;
    bool has(const QString& target) const { return !source(target).isEmpty(); }

    /// Ajonaikainen tai latausvirhe näkymästä: lähteen asettaneelle moduulille (`shell_qml_error`), enintään 20 kertaa kohdetta kohden.
    void reportError(const QString& target, const QString& message);
    /// Liittää näkymän virheet kohteeseen.
    void watch(QmlView* view, const QString& target);

signals:
    /// Kohteen voimassa oleva lähde tai data muuttui.
    void changed(const QString& target);

private:
    struct Layer {
        QPointer<QObject> owner;
        QString source;
        QVariantMap data;
    };
    QObject* sourceOwner(const QString& target) const;

    QHash<QString, QList<Layer>> layers_;
    QHash<QString, int> errorCounts_;
};
