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

/// A QML component (protocol chapter 13): the QML text sent by the module runs in a restricted engine (allowed imports, no
/// network or files, no dynamic code loading). The module and the QML talk only through the `host` object: `host.data`
/// (values set by the module, bindable) and `host.send(name, value)` (an event for the module).
class QmlView : public QQuickWidget {
    Q_OBJECT
public:
    QmlView(ManagedWindow* window, const QString& id, const QVariantMap& initialData);

signals:
    /// The QML's `host.send(name, value)` also for the host's own code (e.g. the shutdown confirmation), in addition to the event bound to the window.
    void qmlEvent(const QString& name, const QJsonValue& value);
    /// A QML run-time error or warning (at most 20 times per view).
    void runtimeError(const QString& message);

public:
    /// Loads (or replaces) the QML source. On an error the earlier content stays and `error` tells the reason.
    bool load(const QString& source, QString* error);

    /// The module's settings: `data` (merges), `data.<key>` (one value; null removes) and `source` (replaces the QML).
    bool setProperty(const QString& property, const QJsonValue& value, QString* error);

    /// The host's own code updates `host.data` values (like the module's `data` setting); null removes a key.
    void mergeData(const QVariantMap& values);

    /// The background color shown before the QML's own content (default the window's color).
    void setBackground(const QColor& color) { setClearColor(color); }

    /// Passes a key to the QML as the `host` object's `keyPressed(key, text, modifiers)` signal (popups that Qt gives no key focus when acting as the window manager).
    void injectKey(int key, const QString& text, int modifiers);

    /// Testing: a property of the root object (object empty) or of the item named by objectName; null = the item is not found.
    QObject* findObject(const QString& objectName) const;
    QVariant rootProperty(const QString& name) const;

    /// Checks the QML text statically (size, imports, forbidden identifiers); returns the error or empty.
    static QString validate(const QString& source);

private:
    QPointer<ManagedWindow> window_;
    QString id_;
    QmlBridge* bridge_;
    int generation_ = 0;
};
