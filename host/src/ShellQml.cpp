#include "ShellQml.h"

#include "QmlView.h"

#include <QJsonObject>
#include <QMetaObject>

ShellQml& ShellQml::instance() {
    static ShellQml s;
    return s;
}

const QStringList& ShellQml::targets() {
    static const QStringList t{"taskbar", "startmenu", "shutdown", "rename", "newname", "contextmenu", "windowframe", "iconpane", "statusbar", "dragghost", "tooltip", "wallpaper", "dialog"};
    return t;
}

QString ShellQml::set(QObject* owner, const QString& target, const QJsonValue& source, const QJsonValue& data) {
    if (!targets().contains(target)) return "target: pitää olla " + targets().join(", ");
    if (!source.isUndefined() && !source.isString()) return "source: pitää olla merkkijono";
    if (!data.isUndefined() && !data.isObject()) return "data: pitää olla objekti";
    if (source.isString()) {
        const QString err = QmlView::validate(source.toString());
        if (!err.isEmpty()) return err;
    } else if (!has(target)) {
        return target + ": lähetä ensin QML-lähde (source)";
    }
    QList<Layer>& list = layers_[target];
    list.removeIf([](const Layer& l) { return l.owner.isNull(); });
    int idx = -1;
    for (int i = 0; i < list.size(); ++i) if (list[i].owner == owner) idx = i;
    if (idx < 0) {
        list.append({owner, QString(), {}});
        idx = int(list.size()) - 1;
    }
    if (source.isString()) {
        list[idx].source = source.toString();
        list.move(idx, int(list.size()) - 1);   // uusin lähde on päällimmäinen
        idx = int(list.size()) - 1;
        errorCounts_.remove(target);
    }
    const QVariantMap values = data.toObject().toVariantMap();
    for (auto it = values.begin(); it != values.end(); ++it) list[idx].data.insert(it.key(), it.value());
    emit changed(target);
    return {};
}

void ShellQml::remove(QObject* owner) {
    QStringList touched;
    for (auto it = layers_.begin(); it != layers_.end(); ++it) {
        const qsizetype before = it.value().size();
        it.value().removeIf([owner](const Layer& l) { return l.owner.isNull() || l.owner == owner; });
        if (it.value().size() != before) touched << it.key();
    }
    for (const QString& t : std::as_const(touched)) emit changed(t);
}

QString ShellQml::source(const QString& target) const {
    const QList<Layer> list = layers_.value(target);
    for (int i = int(list.size()) - 1; i >= 0; --i) if (!list[i].owner.isNull() && !list[i].source.isEmpty()) return list[i].source;
    return {};
}

QObject* ShellQml::sourceOwner(const QString& target) const {
    const QList<Layer> list = layers_.value(target);
    for (int i = int(list.size()) - 1; i >= 0; --i) if (!list[i].owner.isNull() && !list[i].source.isEmpty()) return list[i].owner;
    return nullptr;
}

QVariantMap ShellQml::data(const QString& target) const {
    QVariantMap out;
    for (const Layer& l : layers_.value(target)) {
        if (l.owner.isNull()) continue;
        for (auto it = l.data.begin(); it != l.data.end(); ++it) out.insert(it.key(), it.value());
    }
    return out;
}

void ShellQml::reportError(const QString& target, const QString& message) {
    qWarning().noquote() << QString("%1.qml: %2").arg(target, message.left(300));
    if (errorCounts_[target]++ >= 20) return;
    if (QObject* owner = sourceOwner(target))
        QMetaObject::invokeMethod(owner, "shellQmlError", Qt::QueuedConnection, Q_ARG(QString, target), Q_ARG(QString, message.left(500)));
}

void ShellQml::watch(QmlView* view, const QString& target) {
    connect(view, &QmlView::runtimeError, this, [this, target](const QString& m) { reportError(target, m); });
}
