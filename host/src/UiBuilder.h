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

/// A table's SQLite source, so the connection can be closed and the query run again.
struct TableSource {
    QString file;
    QString query;
    QString connection;   // empty if the source is inline
};

/// One window of a module: its components, input fields and tables.
class ManagedWindow : public QObject {
    Q_OBJECT
public:
    ManagedWindow(ClientConnection* client, const QString& windowId);
    ~ManagedWindow() override;

    ClientConnection* client() const { return client_; }
    const QString& windowId() const { return windowId_; }

    /// The current values of all input components (protocol 3.4).
    QJsonObject formState() const;

    /// Sends the module a `user_action` event.
    void emitUserAction(const QString& actionType, const QString& targetId, const QJsonObject& extra = {});

    QPointer<FrameWindow> sub;   // an ordinary window
    QPointer<QWidget> screen;      // a full-screen view (ScreenWidget) if this is not a window
    QHash<QString, QPointer<QWidget>> widgets;
    QStringList inputIds;
    QString autofocus;   // the component that gets the focus when the view opens
    QHash<QString, TableSource> tables;
    QStringList connNames;   // the open SQLite connections, closed with the window
    bool closedByModule = false;

private:
    ClientConnection* client_;
    QString windowId_;
};

/// Builds the Qt components from the protocol's JSON description (protocol.md chapters 3 and 5).
/// On errors false/null is returned and `code` + `error` tell the reason.
namespace UiBuilder {

QWidget* build(const QJsonObject& windowSpec, ManagedWindow* w, const QString& cacheDir, QString* code, QString* error);

bool setProperty(ManagedWindow* w, const QString& id, const QString& property, const QJsonValue& value,
                 QString* code, QString* error);

bool setTable(ManagedWindow* w, const QString& id, const QJsonObject& dataSource, const QString& cacheDir,
              QString* code, QString* error);

bool refreshTable(ManagedWindow* w, const QString& id, QString* code, QString* error);

}  // namespace UiBuilder
