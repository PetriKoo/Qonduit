#pragma once

#include <QHash>
#include <QJsonObject>
#include <QJsonValue>
#include <QObject>
#include <QPointer>
#include <QString>
#include <QStringList>

class ClientConnection;
class FrameWindow;
class QWidget;

/// Taulukon SQLite-lähde, jotta yhteys voidaan sulkea ja kysely ajaa uudelleen.
struct TableSource {
    QString file;
    QString query;
    QString connection;   // tyhjä, jos lähde on inline
};

/// Moduulin yksi ikkuna: sen komponentit, syöttökentät ja taulukot.
class ManagedWindow : public QObject {
    Q_OBJECT
public:
    ManagedWindow(ClientConnection* client, const QString& windowId);
    ~ManagedWindow() override;

    ClientConnection* client() const { return client_; }
    const QString& windowId() const { return windowId_; }

    /// Kaikkien syöttökomponenttien nykyiset arvot (protokolla 3.4).
    QJsonObject formState() const;

    /// Lähettää moduulille `user_action`-tapahtuman.
    void emitUserAction(const QString& actionType, const QString& targetId, const QJsonObject& extra = {});

    QPointer<FrameWindow> sub;   // tavallinen ikkuna
    QPointer<QWidget> screen;      // täysruudun näkymä (ScreenWidget), jos tämä ei ole ikkuna
    QHash<QString, QPointer<QWidget>> widgets;
    QStringList inputIds;
    QString autofocus;   // komponentti, johon kohdistus siirretään näkymän avautuessa
    QHash<QString, TableSource> tables;
    QStringList connNames;   // avoinna olevat SQLite-yhteydet, suljetaan ikkunan mukana
    bool closedByModule = false;

private:
    ClientConnection* client_;
    QString windowId_;
};

/// Rakentaa Qt-komponentit protokollan JSON-kuvauksesta (spec/host-protocol.md luku 3 ja 5).
/// Virheissä palautetaan false/null ja `code` + `error` kertovat syyn.
namespace UiBuilder {

QWidget* build(const QJsonObject& windowSpec, ManagedWindow* w, const QString& cacheDir, QString* code, QString* error);

bool setProperty(ManagedWindow* w, const QString& id, const QString& property, const QJsonValue& value,
                 QString* code, QString* error);

bool setTable(ManagedWindow* w, const QString& id, const QJsonObject& dataSource, const QString& cacheDir,
              QString* code, QString* error);

bool refreshTable(ManagedWindow* w, const QString& id, QString* code, QString* error);

}  // namespace UiBuilder
