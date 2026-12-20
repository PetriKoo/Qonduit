#pragma once

#include <QByteArray>
#include <QHash>
#include <QJsonObject>
#include <functional>
#include <QLocalServer>
#include <QObject>
#include <QPointer>
#include <QString>

class ManagedWindow;
class QLocalSocket;
class QInputDialog;
class QMessageBox;
class Shell;

/// One module connection: reads the protocol's messages line by line and owns the module's windows.
class ClientConnection : public QObject {
    Q_OBJECT
public:
    ClientConnection(class Server* server, QLocalSocket* socket, int id);
    ~ClientConnection() override;

    int clientId() const { return id_; }
    const QString& app() const { return app_; }

    /// Sends an event to the module (one JSON line).
    void send(const QJsonObject& message);
    bool helloDone() const { return hello_; }
    bool monitorsSubscribed() const { return monitorsSubscribed_; }
    void sendShutdown();

public slots:
    /// A QML error in the host's own views for the module that set the QML (`shell_qml_error`).
    void shellQmlError(const QString& target, const QString& message);

private slots:
    void onReadyRead();
    void onDisconnected();

private:
    void handleLine(const QByteArray& line);
    void handle(const QJsonObject& m);
    void doHello(const QJsonObject& m);
    void createWindow(const QJsonObject& m);
    void createScreen(const QJsonObject& m);
    void wmAction(const QString& action, const QJsonObject& m);
    void closeWindow(const QJsonObject& m);
    void showMessageBox(const QJsonObject& m);
    bool showQmlDialog(const QString& title, const QString& text, const QString& kind, const QStringList& buttons, bool input, const QString& initial,
                       std::function<void(const QString&, const QString&)> done);
    void showPrompt(const QJsonObject& m);
    void objectAction(const QString& action, const QJsonObject& m);
    void debugAction(const QString& action, const QJsonObject& m);
    void debugGeneral(struct DebugCtx& cx);
    void debugQml(struct DebugCtx& cx);
    void debugPane(struct DebugCtx& cx);
    friend struct DebugCtx;
    void sendError(const QString& code, const QString& message, const QJsonObject& ref = {});
    void fail(const QString& code, const QString& message);
    ManagedWindow* windowFor(const QJsonObject& m);
    void teardown();
    QMetaObject::Connection wmKeyConn_;   // the shortcut events (wm_set_keys)
    QMetaObject::Connection wmConn_;   // the subscription to window events (wm_subscribe)

    class Server* server_;
    QLocalSocket* socket_;
    int id_;
    QByteArray buffer_;
    bool hello_ = false;
    bool monitorsSubscribed_ = false;
    bool dead_ = false;
    QString app_;
    QHash<QString, ManagedWindow*> windows_;
    QList<QPointer<QMessageBox>> boxes_;
    QList<QPointer<QInputDialog>> prompts_;
    QList<QPointer<class QmlDialog>> qmlDialogs_;   // message and question windows shown with the module's QML
};

/// Listens for module connections on a Unix socket.
class Server : public QObject {
    Q_OBJECT
public:
    Server(Shell* shell, const QString& socketPath, const QString& cacheDir, bool allowDebug, QObject* parent = nullptr);

    bool start(QString* error);
    void notifyShutdown();

    Shell* shell() const { return shell_; }
    const QString& cacheDir() const { return cacheDir_; }
    bool allowDebug() const { return allowDebug_; }
    QList<ClientConnection*> clients() const { return clients_; }
    ClientConnection* clientById(int id) const;

private slots:
    void onNewConnection();

private:
    Shell* shell_;
    QString socketPath_;
    QString cacheDir_;
    bool allowDebug_;
    QLocalServer server_;
    QList<ClientConnection*> clients_;
    int nextId_ = 1;
};
