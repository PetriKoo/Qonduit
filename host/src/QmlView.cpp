#include "QmlView.h"

#include "UiBuilder.h"

#include <QDir>
#include <QJSValue>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLibraryInfo>
#include <QNetworkAccessManager>
#include <QNetworkReply>
#include <QNetworkRequest>
#include <QQmlAbstractUrlInterceptor>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQmlError>
#include <QQmlNetworkAccessManagerFactory>
#include <QQuickItem>
#include <QRegularExpression>
#include <QTimer>
#include <QUrl>

namespace {

constexpr int kMaxSourceBytes = 256 * 1024;
constexpr int kMaxEventBytes = 64 * 1024;
constexpr int kMaxErrorsPerView = 20;

// --- Hiekkalaatikko: verkko kielletty --------------------------------------------------------

class DenyReply : public QNetworkReply {
public:
    DenyReply(const QNetworkRequest& request, QObject* parent) : QNetworkReply(parent) {
        setRequest(request);
        setUrl(request.url());
        setOperation(QNetworkAccessManager::GetOperation);
        setOpenMode(QIODevice::ReadOnly);
        setError(QNetworkReply::ProtocolUnknownError, "verkko on kielletty QML:ssä");
        QTimer::singleShot(0, this, [this] {
            emit errorOccurred(error());
            emit finished();
        });
    }
    void abort() override {}

protected:
    qint64 readData(char*, qint64) override { return -1; }
};

class DenyManager : public QNetworkAccessManager {
public:
    using QNetworkAccessManager::QNetworkAccessManager;

protected:
    QNetworkReply* createRequest(Operation op, const QNetworkRequest& request, QIODevice* outgoing) override {
        // data:-osoitteet (upotetut kuvat) ovat paikallista dataa, ei verkkoa: Qt purkaa ne itse
        if (request.url().scheme() == "data") return QNetworkAccessManager::createRequest(op, request, outgoing);
        return new DenyReply(request, this);
    }
};

class DenyFactory : public QQmlNetworkAccessManagerFactory {
public:
    QNetworkAccessManager* create(QObject* parent) override { return new DenyManager(parent); }
};

// --- Hiekkalaatikko: vain qrc/data-osoitteet ja Qt:n omat moduulit ---------------------------

class UrlGuard : public QQmlAbstractUrlInterceptor {
public:
    UrlGuard() {
        roots_ << QLibraryInfo::path(QLibraryInfo::QmlImportsPath);
        for (const QString& p : QQmlEngine().importPathList()) roots_ << p;
    }

    QUrl intercept(const QUrl& url, DataType) override {
        const QString scheme = url.scheme();
        if (scheme.isEmpty() || scheme == "qrc" || scheme == "data") return url;
        if (scheme == "file") {   // vain Qt:n QML-moduulikansiot (importit), ei muita tiedostoja
            const QString path = QDir::cleanPath(url.toLocalFile());
            for (const QString& r : std::as_const(roots_)) {
                if (!r.isEmpty() && path.startsWith(QDir::cleanPath(r) + "/")) return url;
            }
        }
        return QUrl("qrc:/qonduit/denied");   // ei olemassa: lataus epäonnistuu (Image.status = Error)
    }

private:
    QStringList roots_;
};

DenyFactory* denyFactory() {
    static DenyFactory f;
    return &f;
}

UrlGuard* urlGuard() {
    static UrlGuard g;
    return &g;
}

QString errorText(const QList<QQmlError>& errors) {
    QStringList lines;
    for (const QQmlError& e : errors) {
        if (lines.size() >= 5) break;
        lines << QString("%1:%2: %3").arg(e.line()).arg(e.column()).arg(e.description());
    }
    return lines.join("; ");
}

}  // namespace

// --- Silta QML:n ja moduulin välillä (`host`) ---------------------------------------------------

class QmlBridge : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap data READ data NOTIFY dataChanged)
public:
    QmlBridge(ManagedWindow* window, const QString& id, QObject* parent) : QObject(parent), window_(window), id_(id) {}

    QVariantMap data() const { return data_; }

    void setData(const QVariantMap& d) {
        data_ = d;
        emit dataChanged();
    }

    // Yhdistää: annetut avaimet päivittyvät, null poistaa avaimen
    void merge(const QVariantMap& m) {
        for (auto it = m.begin(); it != m.end(); ++it) {
            if (it.value().isNull()) data_.remove(it.key());
            else data_.insert(it.key(), it.value());
        }
        emit dataChanged();
    }

    /// Tapahtuma moduulille (`user_action`, action_type `qml_event`): nimi 1–64 merkkiä, arvo enintään 64 kt JSONina.
    Q_INVOKABLE void send(const QString& name, const QJSValue& jsValue = QJSValue()) {
        if (name.isEmpty() || name.size() > 64) return;
        const QJsonValue v = QJsonValue::fromVariant(jsValue.toVariant());   // JS-objektit ja -taulukot muuttuvat JSONiksi
        const QByteArray encoded = QJsonDocument(QJsonArray{v}).toJson(QJsonDocument::Compact);
        if (encoded.size() > kMaxEventBytes) return;
        emit eventSent(name, v);
        if (window_) window_->emitUserAction("qml_event", id_, {{"name", name}, {"value", v}});
    }

    /// Ilmoittaa QML-ajonaikaisen virheen moduulille (`qml_error`), enintään 20 kertaa näkymää kohden.
    void reportError(const QString& message) {
        if (errors_++ >= kMaxErrorsPerView) return;
        emit runtimeError(message);   // isännän omat näkymät (ShellQml) välittävät virheen moduulille
        if (!window_) return;
        window_->emitUserAction("qml_error", id_, {{"message", message.left(500)}});
    }

    /// Isännän ponnahdusikkunoiden näppäimet (PopupGuard): QML kuuntelee `host.onKeyPressed`-signaalia.
    void emitKey(int key, const QString& text, int modifiers) { emit keyPressed(key, text, modifiers); }

signals:
    void dataChanged();
    void keyPressed(int key, const QString& text, int modifiers);
    void runtimeError(const QString& message);
    void eventSent(const QString& name, const QJsonValue& value);

private:
    QPointer<ManagedWindow> window_;
    QString id_;
    QVariantMap data_;
    int errors_ = 0;
};

// --- QmlView ---------------------------------------------------------------------------------------

QmlView::QmlView(ManagedWindow* window, const QString& id, const QVariantMap& initialData)
    : QQuickWidget(new QQmlEngine, nullptr), window_(window), id_(id), bridge_(nullptr) {
    QQmlEngine* eng = engine();
    eng->setParent(this);   // moottori tuhoutuu näkymän mukana
    eng->setOutputWarningsToStandardError(false);
    eng->setNetworkAccessManagerFactory(denyFactory());
    eng->addUrlInterceptor(urlGuard());
    bridge_ = new QmlBridge(window, id, this);
    connect(bridge_, &QmlBridge::eventSent, this, &QmlView::qmlEvent);
    connect(bridge_, &QmlBridge::runtimeError, this, &QmlView::runtimeError);
    bridge_->setData(initialData);
    eng->rootContext()->setContextProperty("host", bridge_);
    connect(eng, &QQmlEngine::warnings, this, [this](const QList<QQmlError>& list) { bridge_->reportError(errorText(list)); });
    connect(this, &QQuickWidget::sceneGraphError, this, [this](QQuickWindow::SceneGraphError, const QString& msg) { bridge_->reportError("scene graph: " + msg); });
    setResizeMode(QQuickWidget::SizeRootObjectToView);
    setMinimumSize(40, 40);
    setClearColor(palette().color(QPalette::Window));
}

QString QmlView::validate(const QString& source) {
    if (source.toUtf8().size() > kMaxSourceBytes) return QString("QML-teksti on liian pitkä (enintään %1 kt)").arg(kMaxSourceBytes / 1024);
    // Importit ovat QML:ssä vain tiedoston alussa: tarkistetaan otsikko rivi riviltä ja kommentit ohittaen
    static const QRegularExpression importRe(R"(^import\s+([A-Za-z][A-Za-z0-9_.]*)(\s+\d+(\.\d+)?)?(\s+as\s+[A-Z][A-Za-z0-9_]*)?\s*;?$)");
    static const QSet<QString> allowed{"QtQuick", "QtQuick.Controls", "QtQuick.Layouts", "QtQuick.Shapes", "QtQml", "QtQml.Models"};
    bool inBlock = false;
    for (QString line : source.split('\n')) {
        line = line.trimmed();
        if (inBlock) {
            const int end = line.indexOf("*/");
            if (end < 0) continue;
            inBlock = false;
            line = line.mid(end + 2).trimmed();
        }
        if (line.isEmpty() || line.startsWith("//")) continue;
        if (line.startsWith("/*")) {
            const int end = line.indexOf("*/", 2);
            if (end < 0) { inBlock = true; continue; }
            line = line.mid(end + 2).trimmed();
            if (line.isEmpty()) continue;
        }
        if (line.startsWith("pragma ") || line.startsWith(".pragma") || line.startsWith(".import")) return "QML: pragma- ja .import-rivit eivät ole sallittuja";
        if (!line.startsWith("import ") && !line.startsWith("import\t")) break;   // otsikko päättyi
        const auto m = importRe.match(line);
        if (!m.hasMatch() || !allowed.contains(m.captured(1))) {
            return "QML: import ei ole sallittu (sallitut: " + QStringList(allowed.begin(), allowed.end()).join(", ") + "): " + line.left(80);
        }
    }
    // Karkea suojaus: dynaaminen koodin ja resurssien lataus ja verkko-/tiedosto-ohjelmointirajapinnat. Ei turvaraja (moduuli ajaa
    // muutenkin käyttäjän oikeuksilla), vaan estää virheet ja kömpelöt kierrot; varsinaisen rajan tekevät URL-vartija ja verkon esto.
    static const QList<QPair<QString, QRegularExpression>> banned = [] {
        QList<QPair<QString, QRegularExpression>> list;
        for (const QString& t : {QString("XMLHttpRequest"), QString("createQmlObject"), QString("createComponent"), QString("openUrlExternally"),
                                 QString("WorkerScript"), QString("LocalStorage")})
            list.append({t, QRegularExpression("\\b" + t + "\\b")});
        list.append({"Qt.include", QRegularExpression("\\bQt\\s*\\.\\s*include\\b")});
        list.append({"eval(", QRegularExpression("(?<![\\w.])eval\\s*\\(")});
        list.append({"Function(", QRegularExpression("(?<![\\w.])Function\\s*\\(")});
        return list;
    }();
    for (const auto& b : banned) {
        if (b.second.match(source).hasMatch()) return "QML: kielletty tunniste '" + b.first + "'";
    }
    return QString();
}

bool QmlView::load(const QString& source, QString* error) {
    const QString problem = validate(source);
    if (!problem.isEmpty()) {
        *error = problem;
        return false;
    }
    QQmlEngine* eng = engine();
    auto* comp = new QQmlComponent(eng, this);
    const QUrl url(QString("qrc:/qonduit/qml/%1-%2.qml").arg(id_).arg(++generation_));
    comp->setData(source.toUtf8(), url);
    if (comp->isError() || !comp->isReady()) {
        *error = comp->isError() ? errorText(comp->errors()) : QString("QML:n lataus ei valmistunut");
        delete comp;
        return false;
    }
    QObject* obj = comp->create(eng->rootContext());
    if (!obj || comp->isError()) {
        *error = errorText(comp->errors());
        delete obj;
        delete comp;
        return false;
    }
    if (!qobject_cast<QQuickItem*>(obj)) {
        *error = "QML:n juuren pitää olla visuaalinen kohde (Item)";
        delete obj;
        delete comp;
        return false;
    }
    setContent(url, comp, obj);
    return true;
}

bool QmlView::setProperty(const QString& property, const QJsonValue& value, QString* error) {
    if (property == "data") {
        if (!value.isObject()) { *error = "data: pitää olla objekti"; return false; }
        bridge_->merge(value.toObject().toVariantMap());
        return true;
    }
    if (property.startsWith("data.") && property.size() > 5) {
        bridge_->merge({{property.mid(5), value.toVariant()}});
        if (value.isNull()) return true;
        return true;
    }
    if (property == "source") {
        if (!value.isString()) { *error = "source: pitää olla merkkijono"; return false; }
        return load(value.toString(), error);
    }
    *error = "ominaisuutta '" + property + "' ei voi asettaa QML-komponentille (data, data.<avain>, source)";
    return false;
}

void QmlView::mergeData(const QVariantMap& values) { bridge_->merge(values); }

void QmlView::injectKey(int key, const QString& text, int modifiers) { bridge_->emitKey(key, text, modifiers); }

QObject* QmlView::findObject(const QString& objectName) const {
    QQuickItem* root = rootObject();
    if (!root) return nullptr;
    if (objectName.isEmpty()) return root;
    // Haku sekä QObject-puusta että visuaalisesta kohdepuusta: Repeaterin ja ListView:n delegaatit ovat vain jälkimmäisessä
    QList<QObject*> queue{root};
    for (int i = 0; i < queue.size(); ++i) {
        QObject* o = queue[i];
        if (o->objectName() == objectName) return o;
        for (QObject* child : o->children()) queue.append(child);
        if (auto* item = qobject_cast<QQuickItem*>(o)) for (QQuickItem* child : item->childItems()) if (!queue.contains(child)) queue.append(child);
    }
    return nullptr;
}

QVariant QmlView::rootProperty(const QString& name) const {
    QQuickItem* root = rootObject();
    return root ? root->property(name.toUtf8().constData()) : QVariant();
}

#include "QmlView.moc"
