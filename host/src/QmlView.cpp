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

// --- Sandbox: network forbidden --------------------------------------------------------

class DenyReply : public QNetworkReply {
public:
    DenyReply(const QNetworkRequest& request, QObject* parent) : QNetworkReply(parent) {
        setRequest(request);
        setUrl(request.url());
        setOperation(QNetworkAccessManager::GetOperation);
        setOpenMode(QIODevice::ReadOnly);
        setError(QNetworkReply::ProtocolUnknownError, "the network is forbidden in QML");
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
        // data: URLs (embedded images) are local data, not network: Qt decodes them itself
        if (request.url().scheme() == "data") return QNetworkAccessManager::createRequest(op, request, outgoing);
        return new DenyReply(request, this);
    }
};

class DenyFactory : public QQmlNetworkAccessManagerFactory {
public:
    QNetworkAccessManager* create(QObject* parent) override { return new DenyManager(parent); }
};

// --- Sandbox: only qrc/data URLs and Qt's own modules ---------------------------

class UrlGuard : public QQmlAbstractUrlInterceptor {
public:
    UrlGuard() {
        roots_ << QLibraryInfo::path(QLibraryInfo::QmlImportsPath);
        for (const QString& p : QQmlEngine().importPathList()) roots_ << p;
    }

    QUrl intercept(const QUrl& url, DataType) override {
        const QString scheme = url.scheme();
        if (scheme.isEmpty() || scheme == "qrc" || scheme == "data") return url;
        if (scheme == "file") {   // only Qt's QML module folders (imports), no other files
            const QString path = QDir::cleanPath(url.toLocalFile());
            for (const QString& r : std::as_const(roots_)) {
                if (!r.isEmpty() && path.startsWith(QDir::cleanPath(r) + "/")) return url;
            }
        }
        return QUrl("qrc:/qonduit/denied");   // does not exist: loading fails (Image.status = Error)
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

// --- The bridge between the QML and the module (`host`) ---------------------------------------------------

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

    // Merges: the given keys are updated, null removes a key
    void merge(const QVariantMap& m) {
        for (auto it = m.begin(); it != m.end(); ++it) {
            if (it.value().isNull()) data_.remove(it.key());
            else data_.insert(it.key(), it.value());
        }
        emit dataChanged();
    }

    /// An event for the module (`user_action`, action_type `qml_event`): a name of 1–64 characters, a value of at most 64 kB as JSON.
    Q_INVOKABLE void send(const QString& name, const QJSValue& jsValue = QJSValue()) {
        if (name.isEmpty() || name.size() > 64) return;
        const QJsonValue v = QJsonValue::fromVariant(jsValue.toVariant());   // JS objects and arrays become JSON
        const QByteArray encoded = QJsonDocument(QJsonArray{v}).toJson(QJsonDocument::Compact);
        if (encoded.size() > kMaxEventBytes) return;
        emit eventSent(name, v);
        if (window_) window_->emitUserAction("qml_event", id_, {{"name", name}, {"value", v}});
    }

    /// Reports a QML run-time error to the module (`qml_error`), at most 20 times per view.
    void reportError(const QString& message) {
        if (errors_++ >= kMaxErrorsPerView) return;
        emit runtimeError(message);   // the host's own views (ShellQml) pass the error on to the module
        if (!window_) return;
        window_->emitUserAction("qml_error", id_, {{"message", message.left(500)}});
    }

    /// Keys of the host's popups (PopupGuard): the QML listens to the `host.onKeyPressed` signal.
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
    eng->setParent(this);   // the engine is destroyed with the view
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
    if (source.toUtf8().size() > kMaxSourceBytes) return QString("the QML text is too long (at most %1 kB)").arg(kMaxSourceBytes / 1024);
    // In QML imports are only at the start of the file: the header is checked line by line, skipping comments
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
        if (line.startsWith("pragma ") || line.startsWith(".pragma") || line.startsWith(".import")) return "QML: pragma and .import lines are not allowed";
        if (!line.startsWith("import ") && !line.startsWith("import\t")) break;   // the header ended
        const auto m = importRe.match(line);
        if (!m.hasMatch() || !allowed.contains(m.captured(1))) {
            return "QML: import not allowed (allowed: " + QStringList(allowed.begin(), allowed.end()).join(", ") + "): " + line.left(80);
        }
    }
    // A rough guard: dynamic loading of code and resources and network/file APIs. Not a security boundary (the module runs
    // with the user's rights anyway), but prevents mistakes and clumsy workarounds; the real boundary is made by the URL guard and the network block.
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
        if (b.second.match(source).hasMatch()) return "QML: forbidden identifier '" + b.first + "'";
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
        *error = comp->isError() ? errorText(comp->errors()) : QString("loading the QML did not finish");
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
        *error = "the QML's root must be a visual item (Item)";
        delete obj;
        delete comp;
        return false;
    }
    setContent(url, comp, obj);
    return true;
}

bool QmlView::setProperty(const QString& property, const QJsonValue& value, QString* error) {
    if (property == "data") {
        if (!value.isObject()) { *error = "data: must be an object"; return false; }
        bridge_->merge(value.toObject().toVariantMap());
        return true;
    }
    if (property.startsWith("data.") && property.size() > 5) {
        bridge_->merge({{property.mid(5), value.toVariant()}});
        if (value.isNull()) return true;
        return true;
    }
    if (property == "source") {
        if (!value.isString()) { *error = "source: must be a string"; return false; }
        return load(value.toString(), error);
    }
    *error = "property '" + property + "' cannot be set on a QML component (data, data.<key>, source)";
    return false;
}

void QmlView::mergeData(const QVariantMap& values) { bridge_->merge(values); }

void QmlView::injectKey(int key, const QString& text, int modifiers) { bridge_->emitKey(key, text, modifiers); }

QObject* QmlView::findObject(const QString& objectName) const {
    QQuickItem* root = rootObject();
    if (!root) return nullptr;
    if (objectName.isEmpty()) return root;
    // Search both the QObject tree and the visual item tree: the delegates of Repeater and ListView are only in the latter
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
