#include "ServerInternal.h"

namespace {

constexpr qsizetype kMaxLine = 16 * 1024 * 1024;
constexpr int kProtocolMajor = 2;
const char* kProtocolVersion = "2.14";

// Creates the directory and makes sure it is used by the owner only
bool securePrivateDir(const QString& path, QString* error) {
    QDir().mkpath(path);
    const QFileInfo fi(path);
    if (!fi.isDir() || fi.ownerId() != geteuid()) {
        *error = "The directory is not owned by the user: " + path;
        return false;
    }
    QFile::setPermissions(path, QFileDevice::ReadOwner | QFileDevice::WriteOwner | QFileDevice::ExeOwner);
    return true;
}

}  // namespace

// --- Server ------------------------------------------------------------------------------------

Server::Server(Shell* shell, const QString& socketPath, const QString& cacheDir, bool allowDebug, QObject* parent)
    : QObject(parent), shell_(shell), socketPath_(socketPath), cacheDir_(cacheDir), allowDebug_(allowDebug) {
    connect(&server_, &QLocalServer::newConnection, this, &Server::onNewConnection);
    connect(shell_, &Shell::monitorsChanged, this, [this] {   // the displays or the primary display changed: to everyone who has done the handshake
        const QJsonObject ev = shell_->monitorsEvent();
        for (ClientConnection* c : std::as_const(clients_)) if (c->monitorsSubscribed()) c->send(ev);
    });
}

bool Server::start(QString* error) {
    if (!securePrivateDir(QFileInfo(socketPath_).absolutePath(), error)) return false;
    if (!securePrivateDir(cacheDir_, error)) return false;

    server_.setSocketOptions(QLocalServer::UserAccessOption);   // only the user can reach the socket
    if (!server_.listen(socketPath_)) {
        if (server_.serverError() == QAbstractSocket::AddressInUseError) {
            QLocalSocket probe;
            probe.connectToServer(socketPath_);
            if (probe.waitForConnected(300)) {
                *error = "Qonduit is already running (" + socketPath_ + ")";
                return false;
            }
            QLocalServer::removeServer(socketPath_);   // a stale socket file
            if (server_.listen(socketPath_)) return true;
        }
        *error = "Opening the socket failed: " + server_.errorString();
        return false;
    }
    return true;
}

void Server::onNewConnection() {
    while (QLocalSocket* socket = server_.nextPendingConnection()) {
        auto* client = new ClientConnection(this, socket, nextId_++);
        clients_ << client;
        connect(client, &QObject::destroyed, this, [this, client] { clients_.removeAll(client); });
    }
}

ClientConnection* Server::clientById(int id) const {
    for (ClientConnection* c : clients_) if (c->clientId() == id) return c;
    return nullptr;
}

void Server::notifyShutdown() {
    for (ClientConnection* c : std::as_const(clients_)) c->sendShutdown();
}

// --- ClientConnection --------------------------------------------------------------------------

ClientConnection::ClientConnection(Server* server, QLocalSocket* socket, int id)
    : QObject(server), server_(server), socket_(socket), id_(id) {
    socket_->setParent(this);
    connect(socket_, &QLocalSocket::readyRead, this, &ClientConnection::onReadyRead);
    connect(socket_, &QLocalSocket::disconnected, this, &ClientConnection::onDisconnected);
}

ClientConnection::~ClientConnection() { teardown(); }

void ClientConnection::send(const QJsonObject& message) {
    if (dead_ || socket_->state() != QLocalSocket::ConnectedState) return;
    socket_->write(QJsonDocument(message).toJson(QJsonDocument::Compact) + '\n');
}

void ClientConnection::shellQmlError(const QString& target, const QString& message) {
    send({{"event", "shell_qml_error"}, {"target", target}, {"message", message}});
}

void ClientConnection::sendShutdown() {
    send({{"event", "shutdown"}});
    socket_->flush();
    socket_->waitForBytesWritten(100);
}

void ClientConnection::sendError(const QString& code, const QString& message, const QJsonObject& ref) {
    QJsonObject e{{"event", "error"}, {"code", code}, {"message", message}};
    for (const char* key : {"request_id", "window_id", "target_id", "item_id"}) {
        if (ref.contains(key)) e.insert(key, ref.value(key));
    }
    send(e);
}

// A serious protocol error: a notice and closing the connection
void ClientConnection::fail(const QString& code, const QString& message) {
    sendError(code, message);
    socket_->flush();
    socket_->disconnectFromServer();
}

void ClientConnection::onReadyRead() {
    buffer_ += socket_->readAll();
    qsizetype idx;
    while (!dead_ && (idx = buffer_.indexOf('\n')) >= 0) {
        const QByteArray line = buffer_.left(idx);
        buffer_.remove(0, idx + 1);
        if (!line.trimmed().isEmpty()) handleLine(line);
    }
    if (!dead_ && buffer_.size() > kMaxLine) fail("line_too_long", "the message is too long");
}

void ClientConnection::handleLine(const QByteArray& line) {
    QJsonParseError pe;
    const QJsonDocument doc = QJsonDocument::fromJson(line, &pe);
    if (!doc.isObject()) {
        if (!hello_) fail("bad_json", "the message is not a JSON object");
        else sendError("bad_json", "the message is not a JSON object: " + pe.errorString());
        return;
    }
    handle(doc.object());
}

ManagedWindow* ClientConnection::windowFor(const QJsonObject& m) {
    ManagedWindow* w = windows_.value(m.value("window_id").toString());
    if (!w) sendError("not_found", "window not found", m);
    return w;
}

void ClientConnection::handle(const QJsonObject& m) {
    const QString action = m.value("action").toString();
    if (!hello_) {
        if (action != "hello") fail("protocol", "the first message must be hello");
        else doHello(m);
        return;
    }

    QString code, err;
    if (action == "hello") {
        sendError("protocol", "hello has already been sent", m);
    } else if (action == "create_window") {
        createWindow(m);
    } else if (action == "close_window") {
        closeWindow(m);
    } else if (action == "set_title") {
        if (ManagedWindow* w = windowFor(m)) {
            if (w->sub) w->sub->setWindowTitle(m.value("title").toString());
            else sendError("bad_property", "a full-screen view has no title", m);
        }
    } else if (action == "set_property") {
        if (ManagedWindow* w = windowFor(m)) {
            if (!UiBuilder::setProperty(w, m.value("target_id").toString(), m.value("property").toString(), m.value("value"), &code, &err)) {
                sendError(code, err, m);
            }
        }
    } else if (action == "set_table") {
        if (ManagedWindow* w = windowFor(m)) {
            if (!UiBuilder::setTable(w, m.value("target_id").toString(), m.value("data_source").toObject(), server_->cacheDir(), &code, &err)) {
                sendError(code, err, m);
            }
        }
    } else if (action == "refresh_table") {
        if (ManagedWindow* w = windowFor(m)) {
            if (!UiBuilder::refreshTable(w, m.value("target_id").toString(), &code, &err)) sendError(code, err, m);
        }
    } else if (action == "message_box") {
        showMessageBox(m);
    } else if (action == "prompt") {
        showPrompt(m);
    } else if (action == "clipboard_set" || action == "clipboard_get") {
        // The file clipboard (protocol 7.14): only for a module that uses the object desktop; the host only moves the paths and the cut/copy mark
        ObjectDesktop* od = server_->shell()->objects();
        if (!od->scene()->typeOwners().contains(this) && !od->hasDesktopFilesOwner(this)) { sendError("not_allowed", "the clipboard requires object types or the desktop_options choice", m); return; }
        QClipboard* cb = QApplication::clipboard();
        if (action == "clipboard_set") {
            QList<QUrl> urls;
            QByteArray gnome(m.value("cut").toBool() ? "cut" : "copy");
            QStringList plain;
            for (const QJsonValue& v : m.value("files").toArray()) {
                const QString p = v.toString();
                if (!p.startsWith('/') || urls.size() >= 200) continue;
                urls << QUrl::fromLocalFile(p);
                gnome += "\n" + QUrl::fromLocalFile(p).toEncoded();
                plain << p;
            }
            if (urls.isEmpty()) { sendError("bad_request", "files: a list of absolute paths", m); return; }
            auto* mime = new QMimeData;
            mime->setUrls(urls);
            mime->setData("x-special/gnome-copied-files", gnome);
            mime->setText(plain.join('\n'));
            cb->setMimeData(mime);
        } else {
            QJsonArray files;
            bool cut = false;
            const QMimeData* mime = cb->mimeData();
            if (mime && mime->hasUrls()) {
                for (const QUrl& u : mime->urls()) if (u.isLocalFile() && files.size() < 200) files.append(u.toLocalFile());
                cut = mime->data("x-special/gnome-copied-files").startsWith("cut");
            }
            send({{"event", "clipboard"}, {"files", files}, {"cut", cut}});
        }
    } else if (action == "subscribe_monitors") {
        monitorsSubscribed_ = true;   // display information now and later on every change
        send(server_->shell()->monitorsEvent());
    } else if (action == "set_primary_monitor" || action == "set_monitor_desktop") {
        // Desktops on several displays (protocol 7.15): choosing the primary display and a display's own desktop container
        ObjectDesktop* od = server_->shell()->objects();
        if (!od->scene()->typeOwners().contains(this) && !od->hasDesktopFilesOwner(this)) { sendError("not_allowed", "the display commands require object types or the desktop_options choice", m); return; }
        if (action == "set_primary_monitor") {
            const QString name = m.value("name").toString();
            bool known = name.isEmpty();
            for (const MonitorInfo& mi : hostMonitorInfos()) if (mi.name == name) known = true;
            if (!known) { sendError("not_found", "display not found: " + name, m); return; }
            setPrimaryMonitor(name);
            server_->shell()->applyMonitors();
        } else {
            QString code, error;
            if (!od->setMonitorDesktop(this, m.value("monitor").toString(), m.value("container_id").toString(), &code, &error)) { sendError(code, error, m); return; }
            server_->shell()->applyMonitors();
        }
    } else if (action == "desktop_options") {
        // Desktop options for the module: accepts_files = files can be dropped on the desktop background (background_files_dropped; protocol 7.14)
        if (m.contains("accepts_files") && !m.value("accepts_files").isBool()) sendError("bad_request", "accepts_files: must be a boolean", m);
        else if (m.contains("accepts_files")) server_->shell()->objects()->setDesktopFilesOwner(this, m.value("accepts_files").toBool());
    } else if (action == "set_start_menu" || action == "set_desktop_menu") {
        // The start menu and the desktop's empty-spot menu (protocol chapter 10)
        QString e;
        const QList<MenuEntry> entries = Menus::parse(m.value("items"), &e);
        bool flat = true;
        if (action == "set_desktop_menu") for (const MenuEntry& x : entries) if (x.kind == MenuEntry::Kind::Submenu) flat = false;
        if (!e.isEmpty()) sendError("bad_menu", e, m);
        else if (!flat) sendError("bad_menu", "submenus are not supported in this menu", m);
        else if (action == "set_start_menu") server_->shell()->setStartMenu(this, entries);
        else server_->shell()->objects()->setDesktopMenu(this, entries);
    } else if (action == "task_menu_subscribe" || action == "task_menu_unsubscribe") {
        // The taskbar's window menu (protocol chapter 14): a subscriber gets task_menu_request events and defines the menu
        server_->shell()->subscribeTaskMenu(this, action == "task_menu_subscribe");
    } else if (action == "popup_menu") {
        if (m.value("menu").toString() != "task") { sendError("bad_request", "menu: the supported value is \"task\"", m); return; }
        const QJsonValue t = m.value("ref");
        if (!t.isDouble()) { sendError("bad_request", "ref: the window's task_id is required", m); return; }
        QString e;
        const QList<MenuEntry> entries = Menus::parse(m.value("items"), &e);
        if (!e.isEmpty() || entries.isEmpty()) { sendError("bad_menu", e.isEmpty() ? "items: empty menu" : e, m); return; }
        QPoint at;
        const bool hasPos = m.value("x").isDouble() && m.value("y").isDouble();
        if (hasPos) at = QPoint(m.value("x").toInt(), m.value("y").toInt());
        QString code;
        if (!server_->shell()->popupTaskMenu(this, t.toInt(), entries, hasPos ? &at : nullptr, &code, &e)) sendError(code, e, m);
    } else if (action == "task_command") {
        const QJsonValue t = m.value("task_id");
        if (!t.isDouble() || !m.value("command").isString()) { sendError("bad_request", "task_id and command are required", m); return; }
        QString code, e;
        if (!server_->shell()->runTaskCommand(t.toInt(), m.value("command").toString(), m, &code, &e)) sendError(code, e, m);
    } else if (action == "set_shell_qml") {
        // The taskbar's and the start menu's look from the module (protocol chapter 13.6): target, source, data
        const QString e = ShellQml::instance().set(this, m.value("target").toString(), m.value("source"), m.value("data"));
        if (!e.isEmpty()) sendError("bad_qml", e, m);
    } else if (action == "set_theme" || action == "set_strings") {
        // Theme and string pack (protocol chapter 9): an invalid value rejects the message, unknown keys are skipped
        const bool theme = action == "set_theme";
        const QJsonValue payload = m.value(theme ? "theme" : "strings");
        QString e;
        QStringList unknown;
        if (!payload.isObject()) {
            sendError(theme ? "bad_theme" : "bad_strings", QString("%1: must be an object").arg(theme ? "theme" : "strings"), m);
        } else if (!(theme ? Theme::instance().setLayer(this, payload.toObject(), &e, &unknown)
                           : Strings::instance().setLayer(this, payload.toObject(), &e, &unknown))) {
            sendError(theme ? "bad_theme" : "bad_strings", e, m);
        } else if (!unknown.isEmpty()) {
            sendError(theme ? "unknown_theme_keys" : "unknown_string_keys", "unknown keys were skipped: " + unknown.join(", "), m);
        }
    } else if (action == "create_screen") {
        createScreen(m);
    } else if (action == "wm_subscribe" || action == "wm_unsubscribe" || action == "wm_list" || action == "wm_set_rules"
               || action == "wm_move_resize" || action == "wm_state" || action == "wm_activate" || action == "wm_close"
               || action == "wm_set_keys" || action == "wm_set_workspaces" || action == "wm_workspace" || action == "wm_move_to_workspace") {
        wmAction(action, m);
    } else if (action == "request_shutdown") {
        // The module's request to shut the desktop down: with confirmation (the default) or at once
        if (m.value("confirm").toBool(true)) QMetaObject::invokeMethod(server_->shell(), "requestShutdown", Qt::QueuedConnection);
        else server_->shell()->shutdownNow();
    } else if (action == "define_type" || action == "define_icon" || action == "item_add" || action == "item_remove" || action == "item_move"
               || action == "item_arrange" || action == "item_update" || action == "drop_result") {
        objectAction(action, m);
    } else if (action.startsWith("debug_") && server_->allowDebug()) {
        debugAction(action, m);
    } else {
        sendError("unknown_action", "unknown action: " + action, m);
    }
}

void ClientConnection::doHello(const QJsonObject& m) {
    const QString version = m.value("protocol_version").toString();
    bool ok = false;
    const int major = version.section('.', 0, 0).toInt(&ok);
    if (!ok || major != kProtocolMajor) {
        fail("version", QString("protocol major version %1 required, got '%2'").arg(kProtocolMajor).arg(version));
        return;
    }
    hello_ = true;
    app_ = m.value("title").toString(m.value("app").toString("moduuli"));
    send({{"event", "welcome"}, {"protocol_version", kProtocolVersion}, {"client_id", id_},
          {"host", QJsonObject{{"name", "qonduit"}, {"version", QONDUIT_VERSION}}}, {"cache_dir", server_->cacheDir()}});

}

void ClientConnection::onDisconnected() {
    if (!dead_ && hello_) server_->shell()->notify(uiFormat("notice.module_ended", {{"app", app_}}));
    teardown();
    deleteLater();
}

// The module's windows and message boxes are closed when the connection ends (protocol chapter 4)
void ClientConnection::teardown() {
    if (dead_) return;
    dead_ = true;
    for (const QPointer<QMessageBox>& b : std::as_const(boxes_)) if (b) b->close();
    for (const QPointer<QInputDialog>& p : std::as_const(prompts_)) if (p) p->close();
    for (const QPointer<QmlDialog>& d : std::as_const(qmlDialogs_)) if (d) { disconnect(d, nullptr, this, nullptr); d->close(); }
    server_->shell()->objects()->clientGone(this);
    server_->shell()->clientGone(this);
    if (wmConn_) QObject::disconnect(wmConn_);
    if (wmKeyConn_) QObject::disconnect(wmKeyConn_);
    if (WindowManager* wm = server_->shell()->windowManager()) {
        wm->removeRules(this);
        wm->removeKeys(this);
    }
    Theme::instance().removeLayer(this);     // the module's theme and text changes are undone
    Strings::instance().removeLayer(this);
    const auto wins = windows_.values();
    for (ManagedWindow* w : wins) {
        w->closedByModule = true;
        if (w->sub) w->sub->close();
        else if (auto* screen = qobject_cast<ScreenWidget*>(w->screen.data())) screen->closeScreen("module", false);
    }
}
