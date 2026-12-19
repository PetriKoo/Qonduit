#include "ServerInternal.h"

namespace {

constexpr qsizetype kMaxLine = 16 * 1024 * 1024;
constexpr int kProtocolMajor = 2;
const char* kProtocolVersion = "2.14";

// Luo kansion ja varmistaa, että se on vain omistajan käytössä
bool securePrivateDir(const QString& path, QString* error) {
    QDir().mkpath(path);
    const QFileInfo fi(path);
    if (!fi.isDir() || fi.ownerId() != geteuid()) {
        *error = "Kansio ei ole omassa omistuksessa: " + path;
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
    connect(shell_, &Shell::monitorsChanged, this, [this] {   // näytöt tai päänäyttö muuttuivat: kaikille kättelyn tehneille
        const QJsonObject ev = shell_->monitorsEvent();
        for (ClientConnection* c : std::as_const(clients_)) if (c->monitorsSubscribed()) c->send(ev);
    });
}

bool Server::start(QString* error) {
    if (!securePrivateDir(QFileInfo(socketPath_).absolutePath(), error)) return false;
    if (!securePrivateDir(cacheDir_, error)) return false;

    server_.setSocketOptions(QLocalServer::UserAccessOption);   // vain käyttäjä itse pääsee socketiin
    if (!server_.listen(socketPath_)) {
        if (server_.serverError() == QAbstractSocket::AddressInUseError) {
            QLocalSocket probe;
            probe.connectToServer(socketPath_);
            if (probe.waitForConnected(300)) {
                *error = "Qonduit on jo käynnissä (" + socketPath_ + ")";
                return false;
            }
            QLocalServer::removeServer(socketPath_);   // vanhentunut socket-tiedosto
            if (server_.listen(socketPath_)) return true;
        }
        *error = "Socketin avaus epäonnistui: " + server_.errorString();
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

// Vakava protokollavirhe: ilmoitus ja yhteyden katkaisu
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
    if (!dead_ && buffer_.size() > kMaxLine) fail("line_too_long", "viesti on liian pitkä");
}

void ClientConnection::handleLine(const QByteArray& line) {
    QJsonParseError pe;
    const QJsonDocument doc = QJsonDocument::fromJson(line, &pe);
    if (!doc.isObject()) {
        if (!hello_) fail("bad_json", "viesti ei ole JSON-objekti");
        else sendError("bad_json", "viesti ei ole JSON-objekti: " + pe.errorString());
        return;
    }
    handle(doc.object());
}

ManagedWindow* ClientConnection::windowFor(const QJsonObject& m) {
    ManagedWindow* w = windows_.value(m.value("window_id").toString());
    if (!w) sendError("not_found", "ikkunaa ei löydy", m);
    return w;
}

void ClientConnection::handle(const QJsonObject& m) {
    const QString action = m.value("action").toString();
    if (!hello_) {
        if (action != "hello") fail("protocol", "ensimmäisen viestin pitää olla hello");
        else doHello(m);
        return;
    }

    QString code, err;
    if (action == "hello") {
        sendError("protocol", "hello on jo lähetetty", m);
    } else if (action == "create_window") {
        createWindow(m);
    } else if (action == "close_window") {
        closeWindow(m);
    } else if (action == "set_title") {
        if (ManagedWindow* w = windowFor(m)) {
            if (w->sub) w->sub->setWindowTitle(m.value("title").toString());
            else sendError("bad_property", "täysruudun näkymällä ei ole otsikkoa", m);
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
        // Tiedostojen leikepöytä (protokolla 7.14): vain oliotyöpöytää käyttävälle moduulille; isäntä siirtää vain polut ja leikkaus/kopio-merkinnän
        ObjectDesktop* od = server_->shell()->objects();
        if (!od->scene()->typeOwners().contains(this) && !od->hasDesktopFilesOwner(this)) { sendError("not_allowed", "leikepöytä vaatii oliotyyppejä tai desktop_options-valinnan", m); return; }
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
            if (urls.isEmpty()) { sendError("bad_request", "files: lista absoluuttisia polkuja", m); return; }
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
        monitorsSubscribed_ = true;   // näyttötiedot nyt ja jatkossa jokaisesta muutoksesta
        send(server_->shell()->monitorsEvent());
    } else if (action == "set_primary_monitor" || action == "set_monitor_desktop") {
        // Usean näytön työpöydät (protokolla 7.15): päänäytön valinta ja näytön oma työpöytäsäiliö
        ObjectDesktop* od = server_->shell()->objects();
        if (!od->scene()->typeOwners().contains(this) && !od->hasDesktopFilesOwner(this)) { sendError("not_allowed", "näyttökomennot vaativat oliotyyppejä tai desktop_options-valinnan", m); return; }
        if (action == "set_primary_monitor") {
            const QString name = m.value("name").toString();
            bool known = name.isEmpty();
            for (const MonitorInfo& mi : hostMonitorInfos()) if (mi.name == name) known = true;
            if (!known) { sendError("not_found", "näyttöä ei löydy: " + name, m); return; }
            setPrimaryMonitor(name);
            server_->shell()->applyMonitors();
        } else {
            QString code, error;
            if (!od->setMonitorDesktop(this, m.value("monitor").toString(), m.value("container_id").toString(), &code, &error)) { sendError(code, error, m); return; }
            server_->shell()->applyMonitors();
        }
    } else if (action == "desktop_options") {
        // Työpöydän asetukset moduulille: accepts_files = työpöydän taustalle voi pudottaa tiedostoja (background_files_dropped; protokolla 7.14)
        if (m.contains("accepts_files") && !m.value("accepts_files").isBool()) sendError("bad_request", "accepts_files: pitää olla totuusarvo", m);
        else if (m.contains("accepts_files")) server_->shell()->objects()->setDesktopFilesOwner(this, m.value("accepts_files").toBool());
    } else if (action == "set_start_menu" || action == "set_desktop_menu") {
        // Käynnistä-valikko ja työpöydän tyhjän kohdan valikko (protokolla luku 10)
        QString e;
        const QList<MenuEntry> entries = Menus::parse(m.value("items"), &e);
        bool flat = true;
        if (action == "set_desktop_menu") for (const MenuEntry& x : entries) if (x.kind == MenuEntry::Kind::Submenu) flat = false;
        if (!e.isEmpty()) sendError("bad_menu", e, m);
        else if (!flat) sendError("bad_menu", "alivalikkoja ei tueta tässä valikossa", m);
        else if (action == "set_start_menu") server_->shell()->setStartMenu(this, entries);
        else server_->shell()->objects()->setDesktopMenu(this, entries);
    } else if (action == "task_menu_subscribe" || action == "task_menu_unsubscribe") {
        // Tehtäväpalkin ikkunavalikko (protokolla luku 14): tilaaja saa task_menu_request-tapahtumat ja määrittelee valikon
        server_->shell()->subscribeTaskMenu(this, action == "task_menu_subscribe");
    } else if (action == "popup_menu") {
        if (m.value("menu").toString() != "task") { sendError("bad_request", "menu: tuettu arvo on \"task\"", m); return; }
        const QJsonValue t = m.value("ref");
        if (!t.isDouble()) { sendError("bad_request", "ref: ikkunan task_id vaaditaan", m); return; }
        QString e;
        const QList<MenuEntry> entries = Menus::parse(m.value("items"), &e);
        if (!e.isEmpty() || entries.isEmpty()) { sendError("bad_menu", e.isEmpty() ? "items: tyhjä valikko" : e, m); return; }
        QPoint at;
        const bool hasPos = m.value("x").isDouble() && m.value("y").isDouble();
        if (hasPos) at = QPoint(m.value("x").toInt(), m.value("y").toInt());
        QString code;
        if (!server_->shell()->popupTaskMenu(this, t.toInt(), entries, hasPos ? &at : nullptr, &code, &e)) sendError(code, e, m);
    } else if (action == "task_command") {
        const QJsonValue t = m.value("task_id");
        if (!t.isDouble() || !m.value("command").isString()) { sendError("bad_request", "task_id ja command vaaditaan", m); return; }
        QString code, e;
        if (!server_->shell()->runTaskCommand(t.toInt(), m.value("command").toString(), m, &code, &e)) sendError(code, e, m);
    } else if (action == "set_shell_qml") {
        // Tehtäväpalkin ja Käynnistä-valikon ulkoasu moduulilta (protokolla luku 13.6): target, source, data
        const QString e = ShellQml::instance().set(this, m.value("target").toString(), m.value("source"), m.value("data"));
        if (!e.isEmpty()) sendError("bad_qml", e, m);
    } else if (action == "set_theme" || action == "set_strings") {
        // Teema ja kielipaketti (protokolla luku 9): virheellinen arvo hylkää viestin, tuntemattomat avaimet ohitetaan
        const bool theme = action == "set_theme";
        const QJsonValue payload = m.value(theme ? "theme" : "strings");
        QString e;
        QStringList unknown;
        if (!payload.isObject()) {
            sendError(theme ? "bad_theme" : "bad_strings", QString("%1: pitää olla objekti").arg(theme ? "theme" : "strings"), m);
        } else if (!(theme ? Theme::instance().setLayer(this, payload.toObject(), &e, &unknown)
                           : Strings::instance().setLayer(this, payload.toObject(), &e, &unknown))) {
            sendError(theme ? "bad_theme" : "bad_strings", e, m);
        } else if (!unknown.isEmpty()) {
            sendError(theme ? "unknown_theme_keys" : "unknown_string_keys", "tuntemattomat avaimet ohitettiin: " + unknown.join(", "), m);
        }
    } else if (action == "create_screen") {
        createScreen(m);
    } else if (action == "wm_subscribe" || action == "wm_unsubscribe" || action == "wm_list" || action == "wm_set_rules"
               || action == "wm_move_resize" || action == "wm_state" || action == "wm_activate" || action == "wm_close"
               || action == "wm_set_keys" || action == "wm_set_workspaces" || action == "wm_workspace" || action == "wm_move_to_workspace") {
        wmAction(action, m);
    } else if (action == "request_shutdown") {
        // Moduulin pyyntö sammuttaa työpöytä: varmistuksella (oletus) tai heti
        if (m.value("confirm").toBool(true)) QMetaObject::invokeMethod(server_->shell(), "requestShutdown", Qt::QueuedConnection);
        else server_->shell()->shutdownNow();
    } else if (action == "define_type" || action == "define_icon" || action == "item_add" || action == "item_remove" || action == "item_move"
               || action == "item_arrange" || action == "item_update" || action == "drop_result") {
        objectAction(action, m);
    } else if (action.startsWith("debug_") && server_->allowDebug()) {
        debugAction(action, m);
    } else {
        sendError("unknown_action", "tuntematon toiminto: " + action, m);
    }
}

void ClientConnection::doHello(const QJsonObject& m) {
    const QString version = m.value("protocol_version").toString();
    bool ok = false;
    const int major = version.section('.', 0, 0).toInt(&ok);
    if (!ok || major != kProtocolMajor) {
        fail("version", QString("protokollan pääversio %1 vaaditaan, saatiin '%2'").arg(kProtocolMajor).arg(version));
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

// Moduulin ikkunat ja viestiruudut suljetaan, kun yhteys päättyy (protokolla luku 4)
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
    Theme::instance().removeLayer(this);     // moduulin teema- ja tekstimuutokset perutaan
    Strings::instance().removeLayer(this);
    const auto wins = windows_.values();
    for (ManagedWindow* w : wins) {
        w->closedByModule = true;
        if (w->sub) w->sub->close();
        else if (auto* screen = qobject_cast<ScreenWidget*>(w->screen.data())) screen->closeScreen("module", false);
    }
}
